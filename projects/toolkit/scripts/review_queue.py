"""Local preflight. Never return diff content or write review decisions."""

import argparse
import json
import re
from pathlib import Path

import bridge
import cg


def queue(repo, ref):
    cg.ROOT = Path(repo).resolve(strict=True)
    tip = cg.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    board = cg.project(cg.load_events(tip))
    result = []
    for task, e in board.items():
        if e["status"] != "review":
            continue
        head = e["evidence"]
        base = e["base"]
        row = dict(task=task, epoch=e["epoch"], base=base, head=head)
        result.append(row)
        if e.get("question") or cg.blockers(board, e):
            row["state"] = "blocked"
        elif head.startswith("sha256:"):
            try:
                raw = cg.retrieve(tip, head)
                raw.decode("utf8")
                row["state"] = (
                    "attachment" if len(raw) <= 65536 and b"\0" not in raw else "manual"
                )
            except ValueError:
                row["state"] = "manual"
        elif not re.fullmatch("[a-f0-9]{7,64}", base) or not re.fullmatch(
            r"(?:[a-f0-9]{40}|[a-f0-9]{64})", head
        ):
            row["state"] = "manual"
        else:
            try:
                full = cg.git(
                    "--no-replace-objects", "rev-parse", "--verify", base + "^{commit}"
                )
                data = bridge.commit_diff((task, str(e["epoch"]), full, head), e)
                row.update(base=full, bytes=len(data.encode()), state="diff")
            except ValueError:
                row["state"] = "manual"
    return dict(tip=tip, items=result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--ref", default=cg.REF)
    a = p.parse_args()
    print(json.dumps(queue(a.repo, a.ref), indent=2, ensure_ascii=False))
