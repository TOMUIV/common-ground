"""Project cross-group dependency changes from a pinned Git event log."""

import argparse
import hashlib
import json
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import cg
from results import dependencies

ACTIONS = {"ask", "resolve", "reopen", "accept", "return", "withdraw"}
MARK = "cg-ack/"


def group(task):
    return task["goal"].partition("/")[0]


def token(event, index, target):
    identity = [index, event, target["id"], target["epoch"]]
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def notices(events, only=None):
    """Only one current notice per source and target, including diamonds."""
    board = cg.project(events)
    latest = {}
    baseline = {}
    confirmed = {}
    for i, e in enumerate(events):
        key = e["id"]
        if e["action"] in {"new", "accept"}:
            baseline[key] = i
        if e["action"] in ACTIONS:
            latest[key] = (i, e)
        if e["action"] == "note" and e["message"].startswith(MARK):
            tag, sep, note = e["message"].partition(" ")
            if sep and note.strip():
                confirmed[key, e["epoch"], e["author"], tag[len(MARK) :]] = i
    for key, target in board.items():
        if only and group(target) != only:
            continue
        for source in sorted(set(dependencies(board, key)) - {key}):
            if source not in latest or group(board[source]) == group(target):
                continue
            index, event = latest[source]
            if index <= baseline.get(key, -1):
                continue
            receipt = token(event, index, target)
            owner = target["owner"] if target["status"] != "open" else None
            if confirmed.get((key, target["epoch"], owner, receipt), -1) > index:
                continue
            yield {
                "from": group(event),
                "source": source,
                "action": event["action"],
                "sourceEpoch": event["epoch"],
                "input": event.get("required_base") or event.get("base"),
                "evidence": event.get("evidence"),
                "time": event["time"],
                "change": event.get("question", {}).get("text")
                if event["action"] == "ask"
                else event["decision"]["answer"]
                if event["action"] == "resolve"
                else event["note"],
                "to": group(target),
                "target": key,
                "epoch": target["epoch"],
                "owner": owner,
                "blocked": cg.blockers(board, target),
                "receipt": receipt,
            }


def acknowledge(snapshot, receipt, actor, reason):
    if not actor or not reason or not reason.strip():
        raise ValueError("需要当前成员和影响说明")
    _, _, events = snapshot
    selected = next((row for row in notices(events) if row["receipt"] == receipt), None)
    if not selected or actor != selected["owner"]:
        raise ValueError("通知已变、已确认或非当前负责人")
    task = cg.project(events)[selected["target"]]
    if cg.state(task, datetime.now(timezone.utc)) == "核查接管":
        raise ValueError("先核对到期任务")
    args = SimpleNamespace(
        id=task["id"],
        action="note",
        by=actor,
        epoch=task["epoch"],
        note=MARK + receipt + " " + reason,
    )
    return cg.publish(snapshot, args)[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--group")
    parser.add_argument("--ack")
    parser.add_argument("--by")
    parser.add_argument("--note")
    parser.add_argument("--origin", action="store_true")
    a = parser.parse_args()
    cg.ROOT = a.repo.resolve(strict=True)
    if Path(cg.git("rev-parse", "--show-toplevel")).resolve() != cg.ROOT:
        parser.error("请指定工作仓库根目录")
    if "origin" in cg.git("remote").splitlines() and not a.origin:
        parser.error("访问共享记录需显式传入 --origin。只读本地缓存用 layout start")
    snapshot = cg.read()
    remote, tip, events = snapshot
    if not tip:
        parser.error("请先核对协作分支")
    if a.ack is not None:
        if a.group:
            parser.error("确认只按指定回执处理")
        print(acknowledge(snapshot, a.ack, a.by, a.note))
    else:
        if a.by or a.note:
            parser.error("缺少 --ack")
        grouped = defaultdict(list)
        for row in notices(events, a.group):
            grouped[row["to"]].append(row)
        print(
            json.dumps(
                {"tip": tip, "remote": remote, "groups": grouped},
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
