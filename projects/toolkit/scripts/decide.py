"""Preview an offline decision bundle. Apply once, against the reviewed Git snapshot."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import cg


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("重复字段")
    return result


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(raw, actor):
    require(
        actor and actor.strip() and actor.isprintable() and len(actor) <= 64,
        "需要有效署名",
    )
    packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    require(
        type(packet) is dict
        and set(packet) == {"schema", "tip", "answers"}
        and packet["schema"] == "cg.decisions/1",
        "答复文件格式错误",
    )
    items = packet["answers"]
    require(
        type(packet["tip"]) is str
        and isinstance(items, list)
        and 1 <= len(items) <= 100,
        "一次提交 1 至 100 条答复",
    )
    return packet


def plan(packet, actor, events, start, t):
    board = cg.project(events)
    changed = {e["id"] for e in events[start:]}
    planned = []
    seen = set()
    for row in packet["answers"]:
        require(
            type(row) is dict
            and set(row) == {"task", "epoch", "question", "answer", "mode"},
            "答复字段不完整",
        )
        key = row["task"]
        require(
            isinstance(key, str) and key in board and key not in seen,
            "任务不存在或重复",
        )
        seen.add(key)
        task = board[key]
        question = task.get("question")
        require(
            type(row["epoch"]) is int
            and row["epoch"] == task["epoch"]
            and question
            and question["text"] == row["question"],
            key + " 问题或轮次已变化",
        )
        affected = {key}
        for parent in reversed(list(board.values())):
            if parent["id"] in affected:
                affected.update(parent.get("needs", []))
        require(
            not affected.intersection(changed), key + " 任务或依赖有新记录，请更新看板"
        )
        text = row["answer"]
        mode = row["mode"]
        require(
            mode in ("resolve", "note")
            and isinstance(text, str)
            and text.strip()
            and len(text) <= 2000
            and all(ch.isprintable() or ch in "\n\r\t" for ch in text),
            "需要有效答复和处理方式",
        )
        a = SimpleNamespace(
            id=key,
            action=mode,
            epoch=task["epoch"],
            by=actor,
            question=question["text"],
            note=text,
            checked=True,
        )
        planned.append(cg.change(board, a, t))
    # Do not clear a dependent task while its input is being renegotiated in this batch.
    holds = {e["id"] for e in planned if e["action"] == "note"}
    for task in board.values():
        if holds.intersection(task.get("needs", [])):
            holds.add(task["id"])
    require(
        not any(e["action"] == "resolve" and e["id"] in holds for e in planned),
        "上游正在讨论变更，请先单独处理",
    )
    return planned


def prepare(raw, actor):
    packet = parse(raw, actor)
    original = cg.endpoint()
    remote, tip, events = cg.read()
    require(bool(original) == remote, "远端配置已变化")
    start = cg.checkpoint(tip, events, packet["tip"])
    planned = plan(
        packet, actor, events, start, datetime.now(timezone.utc).astimezone()
    )
    digest = hashlib.sha256(
        json.dumps(
            [str(cg.ROOT), original, tip, actor, packet], sort_keys=True
        ).encode()
    ).hexdigest()
    return digest, original, remote, tip, events, planned


def decide(repo, file, actor, apply=None):
    cg.ROOT = Path(repo).resolve(strict=True)
    require(
        Path(cg.git("rev-parse", "--show-toplevel")).resolve() == cg.ROOT
        and cg.git("symbolic-ref", "-q", "HEAD", optional=True) != cg.REF,
        "请选择开发仓库根目录",
    )
    with Path(file).open("rb") as stream:
        raw = stream.read(1048577)
    require(len(raw) <= 1048576, "答复文件过大")
    digest, original, remote, tip, events, planned = prepare(raw, actor)
    print("推送到 origin" if remote else "本地写入", cg.ROOT, actor, tip)
    for event in planned:
        resolved = event["action"] == "resolve"
        q = event["decision"] if resolved else event["question"]
        print(
            event["id"], event["goal"], "第", event["epoch"], "轮", event["base"] or "-"
        )
        print("  原问题", json.dumps(q["text"], ensure_ascii=False))
        print(
            "  确认并关闭" if resolved else "  仅留言，保持待决策",
            json.dumps(
                q["answer"] if resolved else event["message"], ensure_ascii=False
            ),
        )
    if apply is None:
        print("预览通过。仅在已获授权并核对全部答复后追加 --apply", digest)
        return digest
    require(apply == digest and cg.endpoint() == original, "预览不再有效，请重新核对")
    rev = cg.save(remote, tip, events + planned)
    print("已写入", len(planned), "条", rev)
    return rev


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--apply")
    a = p.parse_args()
    try:
        decide(a.repo, a.file, a.by, a.apply)
    except (ValueError, OSError, subprocess.TimeoutExpired) as err:
        sys.exit(str(err))
