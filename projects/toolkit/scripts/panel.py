"""Read-only in-chat status. No server, network fetch or generated files."""

import argparse
import json
import os
import subprocess
from pathlib import Path

import cg
import layout

FORMAT = "common-ground/members-v1"
FIELDS = "id goal status owner epoch time expires check blocked verifyCurrent verifySources question evidence required_base base note".split()


def compact(data):
    # Omit event history, receipt bodies and file contents from the client cache.
    return dict(
        format=FORMAT,
        name=data["name"],
        time=data["time"],
        tip=data["tip"],
        remote=data["remote"],
        briefing=data["briefing"],
        tasks=[{k: t[k] for k in FIELDS if k in t} for t in data["tasks"]],
    )


def report(root, member=None, module=None, task=None, offset=0, *, desktop=False):
    if offset < 0:
        raise ValueError("Offset must be nonnegative")
    modules = layout.manifest(root)
    result = dict(project=root.name, modules=sorted(modules or {}), scope="local")
    if not (root / ".git/HEAD").is_file() and not (root / ".git").is_file():
        if modules is None:
            raise ValueError("No project index or Git checkout")
        return dict(result, state="index-only")
    cg.ROOT = root
    if Path(cg.git("rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("Specify the project root")
    remote = "origin" in cg.git("remote").splitlines()
    ref = "refs/remotes/origin/coordination" if remote else cg.REF
    tip = cg.git("rev-parse", "--verify", ref, optional=True)
    if not tip:
        return dict(result, state="no-checkpoint")
    data = cg.board_data(tip, cg.load_events(tip), remote)
    b = data["briefing"]
    categories = ("decisions", "risks", "review", "ready")

    def rank(t):
        return next(
            (v for v, key in enumerate(categories[:3]) if t["id"] in b[key]),
            3 if t["status"] == "active" else 4 if t["status"] == "open" else 5,
        )

    rows = [
        t
        for t in data["tasks"]
        if (not task or t["id"] == task)
        and (not member or (t.get("owner") == member and t["status"] != "open"))
        and (not module or t["goal"].partition("/")[0] == module)
    ]
    rows.sort(key=lambda t: t["time"], reverse=True)
    rows.sort(key=rank)
    if desktop:
        # briefing.summarize appends to ready only for label == "done".
        # Require the terminal lifecycle state too, even if briefing changes.
        usable = set(b["ready"])
        accepted = {t["id"] for t in rows if t["status"] == "done" and t["id"] in usable}
        attention = {t: "待复核" for t in b["review"]}
        attention.update({t: "风险" for t in b["risks"]})
        attention.update({t: "待决策" for t in b["decisions"]})
        return dict(result, state="snapshot", tip=tip, time=data["time"],
                    holding=b["holding"], tasks=rows, attention=attention,
                    accepted=accepted,
                    projectCounts={k: len(b[k]) for k in categories[:3]})
    page = rows[offset : offset + 12]
    keys = {t["id"] for t in page}
    incoming = [
        pair for g in b["groups"].values() for pair in g["incoming"] if pair[1] in keys
    ]
    return dict(
        result,
        state="snapshot",
        tip=tip,
        time=data["time"],
        reference=ref,
        projectCounts={k: len(b[k]) for k in categories},
        holding=b["holding"],
        memberStates=b["counts"],
        members=[
            dict(name=r["owner"], state=r["state"], claims=len(r["duties"]))
            for r in b["members"]
            if any(d["task"] in keys for d in r["duties"])
        ],
        matching=len(rows),
        nextOffset=offset + 12 if offset + 12 < len(rows) else None,
        incoming=incoming,
        overlaps=[s for s in b["overlaps"] if keys.intersection(s)],
        tasks=[{k: t[k] for k in FIELDS if k in t} for t in page],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    for key in ("member", "module", "task"):
        p.add_argument("--" + key)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--desktop", action="store_true", help="Refresh the local Codex summary")
    args = p.parse_args()
    try:
        if any(
            os.getenv(k)
            for k in (
                "GIT_DIR",
                "GIT_WORK_TREE",
                "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY",
            )
        ):
            raise ValueError("Use a clean Git environment")
        if args.desktop:
            if args.member or args.task or args.module or args.offset:
                p.error("Desktop summary is project-wide")
            import desktop
            root = args.repo.resolve(strict=True)
            print(desktop.publish(root, report(root, desktop=True), create=True))
            raise SystemExit(0)
        print(
            json.dumps(
                report(
                    args.repo.resolve(strict=True),
                    args.member,
                    args.module,
                    args.task,
                    args.offset,
                ),
                ensure_ascii=False,
            )
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        p.error(str(e))
