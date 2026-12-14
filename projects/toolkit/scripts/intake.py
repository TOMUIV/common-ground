"""Plan a single human handoff, then copy an exact, reviewed version."""

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from layout import manifest, relative, safe

ROLES = {
    "input": "data",
    "script": "scripts",
    "evidence": "results",
    "candidate": "output",
}
CATEGORIES = {
    "input": {"csv", "tsv", "xlsx", "parquet", "jsonl"},
    "script": {"py", "r", "jl", "sh", "sql", "js", "ts"},
}


def digest(path):
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("需要独立的普通文件")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(256 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def plan(root, name, module=None, role=None):
    if (
        "/" in relative(name)
        or name.startswith(".")
        or name.casefold() in {"agents.md", "readme.md", "claude.md", "gemini.md"}
    ):
        raise ValueError("只处理 buffer 直属的普通材料")
    modules = manifest(root)
    if modules is None:
        raise ValueError("先完成项目登记")
    source = "buffer/" + name
    item = safe(root, source)
    sha = digest(item)
    result = {
        "source": source,
        "sha256": sha,
        "bytes": item.stat().st_size,
        "preserveSource": True,
    }
    # Hints are not permission to publish an input or classify a final result.
    if role is None:
        suffix = item.suffix[1:].casefold()
        result["suggestRole"] = next(
            (r for r, extensions in CATEGORIES.items() if suffix in extensions), None
        )
    if module is None:
        stem = item.stem.casefold()
        result["suggestModules"] = [
            k
            for k in modules
            if re.match(re.escape(k.casefold()) + r"($|[-_. ])", stem)
        ]
    if role is None or (module is None and role != "shared"):
        return dict(result, status="classify")
    if role == "shared":
        if module is not None:
            raise ValueError("共享原件只登记一次，无需模块名")
        folder = "shared/references"
    else:
        if module not in modules or role not in ROLES:
            raise ValueError("请核对登记模块和文件用途")
        if not safe(root, modules[module]).is_dir():
            raise ValueError("找不到登记目录")
        folder = modules[module] + "/" + ROLES[role]
    target = folder + "/" + name
    dest = safe(root, target)
    result.update(module=module, role=role, target=target)
    if dest.exists():
        return dict(
            result,
            status="duplicate"
            if dest.is_file() and digest(dest) == sha
            else "conflict",
        )
    if dest.parent.exists():
        for sibling in sorted(dest.parent.iterdir()):
            try:
                other = safe(root, sibling.relative_to(root).as_posix())
                if (
                    other.is_file()
                    and other.stat().st_size == result["bytes"]
                    and digest(other) == sha
                ):
                    return dict(
                        result,
                        status="duplicate",
                        existing=other.relative_to(root).as_posix(),
                    )
            except (ValueError, OSError):
                # An incomplete duplicate scan must not authorize a copy.
                return dict(result, status="inspect", check=sibling.name)
    token = hashlib.sha256(
        json.dumps([str(root), result], sort_keys=True).encode()
    ).hexdigest()
    return dict(result, status="ready", token=token)


def copy(root, name, module, role, token):
    result = plan(root, name, module, role)
    if result["status"] != "ready" or token != result.get("token"):
        raise ValueError("归位计划已变或不完整，请重新预览")
    source = safe(root, result["source"])
    dest = safe(root, result["target"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    safe(root, result["target"])
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".cg-copy-") as stage:
        data = Path(stage) / "payload"
        with source.open("rb") as src, data.open("xb") as out:
            shutil.copyfileobj(src, out, 256 * 1024)
        if digest(data) != result["sha256"] or digest(source) != result["sha256"]:
            raise ValueError("复制期间发生变化，保留原件。请重新预览")
        safe(root, result["target"])
        if os.name == "nt":
            data.rename(dest)
        else:
            os.link(data, dest)
    result.pop("token")
    return dict(result, status="copied")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("name")
    parser.add_argument("--module")
    parser.add_argument("--role", choices=[*ROLES, "shared"])
    parser.add_argument("--apply", metavar="PLAN_TOKEN")
    a = parser.parse_args()
    root = a.repo.resolve(strict=True)
    args = (root, a.name, a.module, a.role)
    result = copy(*args, a.apply) if a.apply is not None else plan(*args)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError) as exc:
        raise SystemExit(str(exc))
