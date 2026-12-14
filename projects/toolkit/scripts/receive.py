"""Validate a fetched, single offline decision against a local team branch."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import cg


def check(condition):
    if not condition:
        raise ValueError("复核凭据不匹配或任务已变化，请重新核查")


def receive(repo, receipt, task, actor, apply=False):
    cg.ROOT = Path(repo).resolve(strict=True)
    check(Path(cg.git("rev-parse", "--show-toplevel")).resolve() == cg.ROOT)
    check(
        not cg.git("remote")
        and cg.git("symbolic-ref", "-q", "HEAD", optional=True) != cg.REF
    )
    check(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", receipt))
    _, tip, current = cg.read()
    parents = cg.git("rev-list", "--parents", "-n", "1", receipt).split()
    check(len(parents) == 2 and parents[0] == receipt)
    parent = parents[1]
    check(cg.git("merge-base", parent, tip) == parent)
    check(
        cg.git(
            "diff",
            "--no-ext-diff",
            "--no-renames",
            "--name-only",
            parent,
            receipt,
            "--",
        )
        == "events.jsonl"
    )
    reviewed = cg.load_events(receipt)
    prior = cg.load_events(parent)
    event = replay(prior, reviewed, current, tip, task, actor)
    print(task, actor, event["action"], event["evidence"], event["note"])
    if apply:
        return cg.save(False, tip, current + [event], receipt=receipt)


def replay(prior, reviewed, current, tip, task, actor):
    check(
        len(reviewed) == len(prior) + 1
        and reviewed[:-1] == prior
        and current[: len(prior)] == prior
    )
    event = reviewed[-1]
    check(
        event["id"] == task
        and event["author"] == actor
        and event["action"] in ("accept", "return")
    )
    board = cg.project(current)
    affected = {task}
    for e in reversed(list(board.values())):
        if e["id"] in affected:
            affected.update(e.get("needs", []))
    check(not any(e["id"] in affected for e in current[len(prior) :]))
    args = SimpleNamespace(
        id=task,
        action=event["action"],
        epoch=event["epoch"],
        by=actor,
        base=event["base"],
        evidence=event["evidence"],
        note=event["note"],
        checked=True,
    )
    expected = cg.change(board, args, datetime.fromisoformat(event["time"]))
    check(json.dumps(expected, sort_keys=True) == json.dumps(event, sort_keys=True))
    if event["action"] == "accept" and "json_fields" in event:
        cg.check_json(event["json_fields"], cg.retrieve(tip, event["evidence"]))
    return event


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--receipt", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--actor", required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    try:
        rev = receive(a.repo, a.receipt, a.task, a.actor, a.apply)
        if rev:
            print(rev)
    except (OSError, ValueError, KeyError) as exc:
        p.error(str(exc))
