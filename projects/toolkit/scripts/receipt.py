"""Read-only check for a current file submitted after an explicit checkpoint."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import cg


def verify(repo, task, actor, since, branch=None, *, require_tip=False):
    if require_tip and not branch:
        raise ValueError("--require-tip 需要 --branch 指定本地分支")
    cg.ROOT = Path(repo).resolve(strict=True)
    if not since or not cg.normalized(actor):
        raise ValueError("需要检查点和署名")
    remote, tip, events = cg.read()
    start = cg.checkpoint(tip, events, since)
    board = cg.project(events)
    if task not in board:
        raise ValueError("未知任务")
    e = board[task]
    hits = [
        m
        for m in events[start:]
        if m["id"] == task
        and m["action"] == "submit"
        and cg.normalized(m["author"]) == cg.normalized(actor)
    ]
    state = dict(
        task=task,
        by=actor,
        since=since,
        tip=tip,
        remote=remote,
        epoch=e["epoch"],
        owner=e["owner"],
        status=e["status"],
        submissions=len(hits),
        blocked=cg.blockers(board, e),
        pending=bool(e.get("question")),
    )
    if not hits:
        return dict(**state, result="missing")
    last = hits[-1]
    if e["status"] not in ("review", "done") or any(
        e.get(k) != last.get(k) for k in ("epoch", "owner", "evidence", "base", "pins")
    ):
        return dict(**state, result="superseded")
    if state["blocked"] or state["pending"]:
        return dict(**state, result="held")
    extra = {}
    if branch is not None:
        import bridge

        head = e["evidence"]
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head) or not re.fullmatch(
            r"[0-9a-f]{7,64}", e["base"]
        ):
            return dict(**state, result="external")

        def git(*args):
            return cg.git("--no-replace-objects", *args)

        ref = "refs/heads/" + branch
        git("check-ref-format", ref)
        at = git("show-ref", "--verify", "--hash", ref)
        base = git("rev-parse", "--verify", e["base"] + "^{commit}")
        patch = bridge.commit_diff((task, str(e["epoch"]), base, head), e)
        extra = dict(
            branch=ref,
            branchTip=at,
            candidateAtTip=at == head,
            baseCommit=base,
            diffSha256=hashlib.sha256(patch.encode()).hexdigest(),
        )
        relation = subprocess.run(
            [
                "git",
                "-C",
                str(cg.ROOT),
                "--no-replace-objects",
                "merge-base",
                "--is-ancestor",
                head,
                at,
            ],
            check=False,
            timeout=30,
            capture_output=True,
        )
        if relation.returncode not in (0, 1):
            raise ValueError("无法判断候选是否在分支历史中")
        if git("show-ref", "--verify", "--hash", ref) != at:
            raise ValueError("核验期间分支已更新，请重新核对")
        if relation.returncode:
            return dict(**state, **extra, evidence=head, result="off-branch")
        if require_tip and at != head:
            return dict(**state, **extra, evidence=head, result="different-tip")
    elif not e["evidence"].startswith("sha256:"):
        return dict(**state, result="external")
    else:
        cg.retrieve(tip, e["evidence"])
    return dict(
        **state,
        **extra,
        result="submitted" if e["status"] == "review" else "accepted",
        evidence=e["evidence"],
        base=e["base"],
        pins=e.get("pins", {}),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("task")
    p.add_argument("--repo", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--since", required=True)
    p.add_argument(
        "--require-tip", action="store_true", help="require exact local branch tip"
    )
    p.add_argument(
        "--branch",
        help="verify a Git change reachable from this local branch instead of an attachment",
    )
    a = p.parse_args()
    try:
        result = verify(
            a.repo, a.task, a.by, a.since, a.branch, require_tip=a.require_tip
        )
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["result"] in ("submitted", "accepted") else 1)
