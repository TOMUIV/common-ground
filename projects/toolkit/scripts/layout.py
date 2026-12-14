"""Additive project layout and local handoff projections."""

import argparse
import itertools
import json
import os
import re
import stat
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import cg
from results import current_submissions, dependencies

INDEX = ".cg/project.json"
RULES = """# 开工
读 README.md 和 .cg/project.json。任务目标按 模块名/交付物 命名。
首次开工简报项目、模块数、缓冲区和协作版本。无快照说明仅索引。
开工、变更目录和交付前运行 maintain --repo .。检查职责和路径，按任务范围用 --module 登记，核对预览后加 --apply TOKEN。缺说明可用 --purpose 补写。更新模块说明，记录未决项。
用 layout start --by 自己的署名 查本地快照。开工前刷新 board 和自己的 inbox，查重后再认领。
输入变化时核对下游，通知受影响的任务。保留旧证据，独立复核后再引用。
实验和缓存放仓外。交接记录轮次、输入、证据、未做事项和下次检查时间。
"""
ROOT_NAMES = {
    ".git",
    ".cg",
    "AGENTS.md",
    "README.md",
    ".gitignore",
    ".gitattributes",
    ".bigproject.json",
    "projects",
    "shared",
    "buffer",
    "archive",
    ".trash",
    ".tools",
}


def relative(key):
    if not isinstance(key, str) or not key:
        raise ValueError("路径不能为空")
    for part in key.split("/"):
        if (
            not re.fullmatch(r"[\w. -]+", part)
            or part.endswith((".", " "))
            or part.casefold() == ".git"
            or re.fullmatch(r"(?i:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", part)
        ):
            raise ValueError(f"不支持的目录名 {part!r}")
    return key


def safe(root, key):
    path = root
    for part in relative(key).split("/"):
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"拒绝跨链接访问 {key}")
        if path.is_dir() and os.path.lexists(path / ".git"):
            raise ValueError(f"独立 Git 仓库需单独管理 {key}")
    return path


def validate(modules):
    if not isinstance(modules, dict):
        raise TypeError("modules 需要名称到路径的映射")
    seen = set()
    for name, path in modules.items():
        if not re.fullmatch(r"[\w-]+", name) or name.casefold() in seen:
            raise ValueError(f"模块名无效或重复 {name}")
        seen.add(name.casefold())
        if relative(path).split("/")[0].casefold() in {
            ".cg",
            ".tools",
            ".trash",
            "archive",
            "buffer",
            "shared",
        }:
            raise ValueError(f"保留位置 {path}")
    paths = sorted(p.casefold() + "/" for p in modules.values())
    if any(b.startswith(a) for a, b in itertools.pairwise(paths)):
        raise ValueError("模块目录重叠")
    return modules


def manifest(root):
    path = safe(root, INDEX)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 262144:
        raise ValueError("项目索引需要普通小文件")
    data = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("未知项目索引版本")
    return validate(data.get("modules"))


def prepare(root, action, specs, apply):
    old = manifest(root)
    modules = {}
    for spec in specs:
        name, sep, path = spec.partition("=")
        if name in modules or (action == "create" and sep):
            raise ValueError("新建只填模块名，同名只登记一次")
        modules[name] = path if sep else "projects/" + name
    if old is not None:
        if specs and modules != old:
            raise ValueError("已有索引与请求不同，请核对 .cg/project.json")
        return {"created": [], "existing": INDEX, "audit": audit(root, old)}
    if (
        action == "create"
        and root.exists()
        and any(p.name != ".git" for p in root.iterdir())
    ):
        raise ValueError("已有文件，请用 adopt 预览")
    if action == "adopt" and not root.is_dir():
        raise ValueError("找不到已有项目")
    validate(modules)
    files = {
        "AGENTS.md": RULES,
        "README.md": "# 项目入口\n\n模块路径见 .cg/project.json。开工读 AGENTS.md。\n",
    }
    if action == "create":
        from maintain import render

        files.update(
            {
                "projects/_index.md": render(
                    None, modules, {k: v + "/README.md" for k, v in modules.items()}, {}
                ).decode(),
                "shared/registry/README.md": "# 共享输入\n\n登记来源、版本、适用范围和维护者。受限原件留在授权位置。\n",
                "buffer/README.md": "# 待归位材料\n\n核对来源、权限和用途后再归位。原件默认仅本地保存。\n",
                ".gitignore": "buffer/*\n!buffer/README.md\n.trash/\n.tools/\nboard.html\n",
            }
        )
    for name, key in modules.items():
        path = safe(root, key)
        if action == "adopt":
            if not path.is_dir():
                raise ValueError(f"找不到模块 {key}")
        else:
            files[key + "/README.md"] = (
                f"# {name}\n\n记录目标、输入版本、复现步骤和验收方法。\n按需使用 data、scripts、results、output 存放输入、脚本、证据和交付物。\n"
            )
    settings = {"version": 1, "modules": modules}
    if action == "create":
        settings["checkHandoff"] = True
    content = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    if len(content.encode()) > 262144:
        raise ValueError("项目索引过大")
    files[INDEX] = content
    plan = {}
    kept = []
    for key, value in files.items():
        target = safe(root, key)
        if target.exists():
            if not target.is_file():
                raise ValueError(f"文件位置被占用 {key}")
            kept.append(key)
        else:
            plan[key] = value
    result = {
        "modules": modules,
        "preserved": kept,
        "audit": audit(root, modules, plan) if action == "adopt" else [],
    }
    if not apply:
        return dict(
            result,
            preview=list(plan),
            gitInit=action == "create" and not (root / ".git").exists(),
        )
    if action == "create" and not (root / ".git").exists():
        root.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "-C", str(root), "init", "-q", "-b", "main"], check=True, timeout=20
        )
    for key, value in plan.items():
        path = safe(root, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(value)
    return dict(result, created=list(plan), audit=audit(root, modules))


def audit(root, modules, planned=()):
    findings = []
    for key in ["README.md", "AGENTS.md", INDEX] + [
        p + "/README.md" for p in modules.values()
    ]:
        if key in planned:
            continue
        try:
            if not safe(root, key).is_file():
                findings.append("缺少入口 " + key)
        except (ValueError, NotADirectoryError):
            findings.append("需人工核对 " + key)
    known = ROOT_NAMES | {p.split("/")[0] for p in modules.values()}
    if not (root / ".git").exists():
        findings.append("未发现 Git 仓库")
    for folder in ("", "projects", "buffer"):
        try:
            parent = safe(root, folder) if folder else root
        except ValueError:
            findings.append("跳过链接或外部仓库 " + folder)
            continue
        if not parent.is_dir():
            continue
        for item in parent.iterdir():
            key = item.relative_to(root).as_posix()
            if not folder and item.name == ".git":
                continue
            try:
                safe(root, key)
            except ValueError:
                findings.append("需人工核对 " + key)
                continue
            if not folder and item.name not in known:
                findings.append("根目录待分类 " + key)
            if folder == "buffer" and item.name != "README.md":
                findings.append("待归位 " + key)
            if (
                folder == "projects"
                and item.name != "_index.md"
                and not any(
                    p == key or p.startswith(key + "/") for p in modules.values()
                )
            ):
                findings.append("未登记 " + key)
    return sorted(findings)


def brief(modules, events, impact=None):
    board = cg.project(events)
    now = datetime.now(timezone.utc)
    current = current_submissions(board, events)
    chosen = set(board)
    if impact:
        if impact not in board:
            raise ValueError("未知来源任务")
        downstream = defaultdict(set)
        for key, e in board.items():
            for upstream in e.get("needs", []):
                downstream[upstream].add(key)
        chosen = set()
        pending = [impact]
        while pending:
            key = pending.pop()
            if key not in chosen:
                chosen.add(key)
                pending.extend(downstream[key] - chosen)
    groups = {}
    counts = defaultdict(int)
    for key, e in board.items():
        if key not in chosen:
            continue
        name = e["goal"].split("/")[0]
        group = groups.setdefault(name, {"path": modules.get(name), "tasks": []})
        row = cg.view(board, e, now)
        missing = (
            sorted(set(dependencies(board, key)) - current) if row["usable"] else []
        )
        if e.get("question"):
            state = "待决策"
        elif row["blocked"]:
            state = "依赖受阻"
        elif missing:
            state = "待核对"
        else:
            state = {
                "done": "已验收",
                "open": "可认领",
                "review": "待复核",
                "active": "进行中",
            }.get(row["display"], row["display"])
        counts[state] += 1
        task = {
            k: e[k]
            for k in (
                "id",
                "goal",
                "owner",
                "epoch",
                "base",
                "required_base",
                "evidence",
                "needs",
                "pins",
                "note",
                "check",
                "expires",
                "question",
            )
            if k in e
        }
        group["tasks"].append(
            dict(task, state=state, blocked=row["blocked"], verify=missing)
        )
    return {
        "time": cg.stamp(now),
        "impact": impact,
        "counts": dict(counts),
        "groups": groups,
    }


def summarize(report):
    """Preserve drill-down IDs without repeating handoff notes or evidence."""
    for group in report["groups"].values():
        by_state = defaultdict(list)
        for item in group.pop("tasks"):
            by_state[item["state"]].append(item["id"])
        group["byState"] = dict(by_state)


def start(root, actor, ref, tip):
    modules = manifest(root)
    report = {
        "managed": modules is not None,
        "modules": modules or {},
        "audit": audit(root, modules or {}),
        "snapshot": ref,
        "tip": tip or None,
        "offline": True,
        "actor": actor,
        "firstRead": ["AGENTS.md", "README.md"],
        "next": [],
    }
    if modules is not None:
        from maintain import reconcile

        try:
            report["maintenance"] = reconcile(root)
        except (ValueError, OSError) as exc:
            report["maintenance"] = {"error": str(exc)}
        report["next"].append("核对 maintenance，按认领范围同步索引，保留未决事项")
        report["firstRead"].append(INDEX)
        report["next"].append("MCP 写入前读完 rules 和目标模块规则")
    else:
        report["next"].append("先预览 layout adopt 并核对已有约定")
    if not tip:
        report["next"].append("没有本地快照。先核对共享分支，新项目才初始化")
        return report
    events = cg.load_events(tip)
    from team import notices

    pending = defaultdict(list)
    for row in notices(events):
        pending[row["to"]].append([row["source"], row["target"]])
    report["teamUpdates"] = dict(pending)
    report["briefing"] = cg.board_data(tip, events, False)["briefing"]
    view = brief(modules or {}, events)
    now = datetime.fromisoformat(view["time"])
    summarize(view)
    for group in view["groups"].values():
        group["acceptedCount"] = len(group["byState"].pop("已验收", []))
    report.update(view)
    report["unmapped"] = sorted(k for k in view["groups"] if k not in (modules or {}))
    rows = cg.inbox(events, cg.project(events), actor, now, 0)
    report["inbox"] = [
        {k: item[k] for k in ("task", "epoch", "role", "reasons", "changes")}
        for item in rows
        if item["reasons"] or item["status"] != "done"
    ]
    report["otherHistoryCount"] = len(rows) - len(report["inbox"])
    report["next"].append("刷新 board 和个人 inbox，检查已有任务后再认领")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["create", "adopt", "audit", "brief", "start"]
    )
    parser.add_argument("--by")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--module", action="append", default=[])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--impact")
    parser.add_argument("--summary", action="store_true")
    a = parser.parse_args()
    if (a.action == "start") != (a.by is not None) or (
        a.by is not None and not a.by.strip()
    ):
        parser.error("仅 start 要求 --by 成员")
    if a.action not in ("create", "adopt") and (a.apply or a.module):
        parser.error("--apply 和 --module 仅用于 create 或 adopt")
    if (a.impact or a.summary) and a.action != "brief":
        parser.error("--impact 和 --summary 仅用于 brief")
    if any(
        os.environ.get(k)
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
    ):
        parser.error("请在普通终端运行")
    if a.repo.is_symlink() or (
        a.repo.exists()
        and getattr(a.repo.lstat(), "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        parser.error("请指定实际目录，不能使用链接入口")
    root = a.repo.resolve()
    if a.action in ("create", "adopt"):
        output = prepare(root, a.action, a.module, a.apply)
    elif a.action == "audit":
        output = {"audit": audit(root, manifest(root) or {})}
    else:
        cg.ROOT = root
        if Path(cg.git("rev-parse", "--show-toplevel")).resolve() != root:
            raise ValueError("请指定 Git 项目根")
        ref = (
            "refs/remotes/origin/coordination"
            if "origin" in cg.git("remote").splitlines()
            else cg.REF
        )
        tip = cg.git("rev-parse", "--verify", ref, optional=True)
        if a.action == "start":
            print(json.dumps(start(root, a.by, ref, tip), ensure_ascii=False, indent=2))
            return
        if not tip:
            raise ValueError("没有本地协调快照，请先核对 board 或初始化协作分支")
        output = dict(
            brief(manifest(root) or {}, cg.load_events(tip), a.impact),
            snapshot=ref,
            offline=True,
            tip=tip,
        )
        if a.summary:
            summarize(output)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
