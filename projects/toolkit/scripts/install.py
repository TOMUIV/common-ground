"""Install a reviewed source checkout into user skill directories."""

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import portable

ROOT = Path(__file__).resolve().parents[3]
NAME = "common-ground"
STAMP = ".cg-installed.json"
CLIENTS = {"codex": ".agents", "opencode": ".config/opencode", "claude": ".claude"}
DOCS = ("authority.md", "README.md", "portable.md", "mcp.md", "PROTOCOL.md")
FILES = {*DOCS, "SKILL.md", "cg.pyz"}


def linked(path):
    return path.is_symlink() or (
        path.exists()
        and bool(
            getattr(path.lstat(), "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        )
    )


def destinations(home, clients):
    home = home.resolve(strict=True)
    requested = [home / CLIENTS[name] / "skills" for name in clients]
    legacy = home / ".codex/skills"
    if "codex" in clients and os.path.lexists(legacy / NAME):
        requested.append(legacy)
    for parent in dict.fromkeys(p.resolve() for p in requested):
        if not parent.is_relative_to(home) or parent.name != "skills":
            raise ValueError(f"Check skill directory redirect: {parent}")
        yield parent / NAME


def hashes(folder):
    result = {}
    for path in folder.iterdir():
        if linked(path) or not path.is_file() or path.name not in FILES | {STAMP}:
            raise ValueError(f"Unmanaged entry: {path}")
        if path.name != STAMP:
            result[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def build(folder):
    folder.mkdir()
    shutil.copyfile(ROOT / "skills" / NAME / "SKILL.md", folder / "SKILL.md")
    for doc in DOCS:
        shutil.copyfile(ROOT / "projects/toolkit" / doc, folder / doc)
    portable.build(folder / "cg.pyz")
    for command in ("layout", "bridge", "intake"):
        subprocess.run(
            [sys.executable, "-I", "-X", "utf8", folder / "cg.pyz", command, "--help"],
            stdout=subprocess.DEVNULL,
            check=True,
            timeout=20,
        )
    versions = hashes(folder)
    (folder / STAMP).write_text(json.dumps(versions, sort_keys=True), encoding="utf8")
    return versions


def inspect(folder, expected, remove, legacy):
    if linked(folder):
        raise ValueError(f"Refusing linked installation: {folder}")
    if not folder.exists():
        return "absent" if remove else "install"
    actual = hashes(folder)
    marker = folder / STAMP
    if marker.exists():
        if not actual.keys() <= FILES or json.loads(marker.read_bytes()) != actual:
            raise ValueError(f"Local modifications in {folder}")
    elif not (
        legacy
        and not remove
        and actual.keys() == FILES
        and (folder / "SKILL.md")
        .read_text(encoding="utf8")
        .startswith("---\nname: common-ground\n")
    ):
        raise ValueError(
            f"Unmanaged installation: {folder}. Inspect it before using --adopt-legacy."
        )
    if remove:
        return "retire"
    return "current" if actual == expected and marker.exists() else "upgrade"


def apply(folder, source, expected, action, legacy):
    parent = folder.parent
    parent.mkdir(parents=True, exist_ok=True)
    if parent.resolve() != parent:
        raise ValueError("Destination changed")
    backup = None
    with tempfile.TemporaryDirectory(dir=parent.parent, prefix=".cg-stage-") as tmp:
        stage = Path(tmp) / NAME
        if action != "retire":
            shutil.copytree(source, stage)
            if inspect(stage, expected, False, False) != "current":
                raise ValueError("Staging failed")
        if inspect(folder, expected, action == "retire", legacy) != action:
            raise ValueError("Installation changed. Inspect again.")
        if action in ("upgrade", "retire"):
            backup = (
                Path(tempfile.mkdtemp(dir=parent.parent, prefix=".cg-backup-")) / NAME
            )
            folder.rename(backup)
        if action != "retire":
            try:
                stage.rename(folder)
            except OSError:
                if backup and not os.path.lexists(folder):
                    backup.rename(folder)
                raise
    return str(backup) if backup else None


def install(home, clients, write=False, remove=False, legacy=False):
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / NAME
        expected = {} if remove else build(source)
        plan = [
            (folder, inspect(folder, expected, remove, legacy))
            for folder in destinations(home, clients)
        ]
        rows = []
        for folder, action in plan:
            row = {"path": str(folder), "action": action}
            if write and action not in ("current", "absent"):
                row["backup"] = apply(folder, source, expected, action, legacy)
                row["verified"] = inspect(folder, expected, remove, False)
            rows.append(row)
        return {
            "preview": not write,
            "locations": rows,
            "sha256": expected.get("cg.pyz"),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--client", action="append", choices=list(CLIENTS), required=True)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--adopt-legacy", action="store_true")
    args = p.parse_args()
    if sys.version_info < (3, 10) or shutil.which("git") is None:
        p.error("Use Python 3.10+ and Git")
    try:
        print(
            json.dumps(
                install(
                    Path.home(), args.client, args.apply, args.remove, args.adopt_legacy
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
