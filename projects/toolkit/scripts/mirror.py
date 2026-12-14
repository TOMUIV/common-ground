"""Opt in to an on-demand dashboard in this checkout's private Git directory."""

import argparse
import stat
import subprocess
import time
from pathlib import Path

import cg
import json
import os
import tempfile
import panel


def destination(root):
    dest = root / ".git/cg-local/status.json"
    for p in (root / ".git", dest.parent, dest):
        try:
            info = p.lstat()
        except FileNotFoundError:
            break
        if (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            or (p == dest and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))
            or (p != dest and not stat.S_ISDIR(info.st_mode))
        ):
            raise ValueError("需要独立副本的普通 Git 目录和本机快照")
    return dest


def refresh(api, *, enable=False):
    root = api.ROOT
    dest = destination(root)
    if not enable and not dest.exists():
        raise ValueError("未启用私有看板，先核实本机目录再加 --enable")
    if Path(api.git("rev-parse", "--absolute-git-dir")).resolve() != root / ".git":
        raise ValueError("需要独立 Git 目录")
    dest.parent.mkdir(exist_ok=True, mode=0o700)
    lock = dest.parent / "writing"
    for attempt in range(21):
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if attempt == 20:
                raise ValueError("快照忙，请稍后刷新") from None
            time.sleep(0.05)
    try:
        remote = "origin" in api.git("remote").splitlines()
        ref = "refs/remotes/origin/coordination" if remote else api.REF
        tip = api.git("rev-parse", "--verify", ref, optional=True)
        if not tip:
            raise ValueError("没有本地协调快照")
        data = api.board_data(tip, api.load_events(tip), remote)
        destination(root)
        if not enable and not dest.exists():
            raise ValueError("已关闭快照")
        payload = json.dumps(panel.compact(data), ensure_ascii=False).encode()
        if len(payload) > 16 * 1024 * 1024:
            raise ValueError("Client cache exceeds 16 MiB")
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
            temp = Path(handle.name)
        try:
            temp.write_bytes(payload)
            destination(root)
            if dest.exists():
                if dest.stat().st_size > 16 * 1024 * 1024:
                    raise ValueError("Client cache too large")
                old=json.loads(dest.read_bytes())
                if not isinstance(old,dict) or old.get("format") != panel.FORMAT:
                    raise ValueError("Unrecognized client cache")
                os.replace(temp, dest)
            elif enable:
                if os.name == "nt":
                    os.rename(temp, dest)
                else:
                    os.link(temp, dest)
            else:
                raise ValueError("View disabled")
        finally:
            temp.unlink(missing_ok=True)
        return dest, tip
    finally:
        lock.rmdir()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--enable", action="store_true")
    a = p.parse_args()
    try:
        cg.ROOT = a.repo.resolve(strict=True)
        if Path(cg.git("rev-parse", "--show-toplevel")).resolve() != cg.ROOT:
            raise ValueError("请指定 Git 根目录")
        print(*refresh(cg, enable=a.enable))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        p.error(str(e))
