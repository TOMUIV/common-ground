"""Export explicitly pinned, accepted results to a single offline HTML file."""

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
from datetime import datetime
from html import escape
from pathlib import Path

import cg

PREFIX = b"<!doctype html><!-- CG results "
STYLE = """body{margin:4vh auto;padding:0 5%;max-width:760px;background:#f6f5ef;color:#172f32;font:16px/1.65 system-ui;overflow-wrap:anywhere}
article{background:white;padding:1rem 1.4rem;margin:1rem 0;border-left:4px solid #19745e}
aside{padding:.6rem 1rem;background:#fff0da;margin:.5rem 0}
h1,h2,p{margin:.3rem 0}h2{font-size:1.1rem}small,code{color:#456366}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.6 monospace}"""


def pins(items):
    result = {}
    for item in items:
        task, sep, ref = item.partition("=")
        if (
            not sep
            or not re.fullmatch(r"[\w.-]+", task)
            or task in result
            or not re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}|[a-f0-9]{40}", ref)
        ):
            raise ValueError("逐项指定 任务号=完整提交号或附件摘要，不重复")
        result[task] = ref
    if not result or len(result) > 32:
        raise ValueError("选择 1 至 32 项")
    return result


def head():
    return cg.git(
        "--no-replace-objects", "rev-parse", "--verify", "HEAD", optional=True
    )


def branch_head(branch):
    if branch is None:
        return head()
    ref = "refs/heads/" + branch
    if ref == cg.REF:
        raise ValueError("请指定成果分支，不能使用协作记录分支")
    cg.git("check-ref-format", ref)
    oid = cg.git(
        "--no-replace-objects", "show-ref", "--verify", "--hash", ref, optional=True
    )
    if (
        oid
        and cg.git("--no-replace-objects", "cat-file", "-t", oid, optional=True)
        == "commit"
    ):
        return oid
    return ""


def dependencies(board, task):
    pending = [task]
    seen = set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        yield key
        pending.extend(board[key].get("needs", []))


def matches_tip(board, task, revision, tip):
    for key in dependencies(board, task):
        item = board[key]
        evidence = item["evidence"]
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", evidence) and (
            not revision or revision == tip or evidence != revision
        ):
            return False
    return True


def current_submissions(board, events):
    """Use event order. A later approval alone cannot refresh the submission."""
    current = set()
    for event in events:
        key = event["id"]
        if key not in board or event.get("epoch") != board[key]["epoch"]:
            continue
        if event["action"] == "submit":
            if event.get("evidence") and event["evidence"] == board[key].get(
                "evidence"
            ):
                current.add(key)
            else:
                current.discard(key)
        elif event["action"] not in ("accept", "note"):
            # resolve, return, reopen and unrecognized transitions invalidate
            # the old submission. Only a new matching submit restores it.
            current.discard(key)
    return current


def render(
    selected,
    tip,
    events,
    now,
    revision,
    *,
    branch=None,
    require_tip=False,
    require_current=False,
):
    board = cg.project(events)
    current = current_submissions(board, events) if require_current else None
    cards = []
    count = 0
    for task, ref in selected.items():
        e = board.get(task)
        if not e or not cg.view(board, e, now)["usable"]:
            reason = "暂不可引用"
        elif ref != e["evidence"]:
            reason = "版本已变，请重新选择"
        elif require_current and not current.issuperset(dependencies(board, task)):
            reason = "有后续裁决或缺少提交记录，已隐藏"
        elif require_tip and not matches_tip(board, task, revision, tip):
            reason = "分支或依赖版本无法确认，已隐藏"
        else:
            try:
                if ref.startswith("sha256:"):
                    label = "附件" if require_tip else "附件，未核对上游代码版本"
                    text = cg.retrieve(tip, ref).decode("utf-8-sig")
                    if "\x00" in text:
                        raise ValueError("binary")
                else:

                    def git(*args):
                        return cg.git("--no-replace-objects", *args)

                    if (
                        not revision
                        or revision == tip
                        or len(ref) != len(revision)
                        or git("cat-file", "-t", ref) != "commit"
                        or git("merge-base", revision, ref) != ref
                    ):
                        raise ValueError("off branch")
                    text = git("show", "-s", "--no-notes", "--format=%s", ref)
                    label = (
                        "导出时的顶端提交"
                        if ref == revision
                        else "历史提交，未核对后续改动"
                    )
            except (ValueError, subprocess.TimeoutExpired):
                reason = "内容未核实"
            else:
                count += 1
                cards.append(
                    f"<article><small>{escape(task)} · 第 {escape(str(e['epoch']))} 轮 · {label}</small><h2>{escape(e['goal'])}</h2><pre>{escape(text)}</pre><code>{escape(ref)}</code></article>"
                )
                continue
        cards.append(f"<aside>{escape(task)} · {reason}</aside>")
    policy = (
        ""
        if branch is None
        else f"<p>本地分支 {escape(branch)} · {'Git 提交须与分支顶端一致' if require_tip else '允许历史提交'}</p>"
    )
    if require_current:
        policy += "<p>成果及全部依赖须在各自最新裁决后提交。</p>"
    return f"""<html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>项目成果</title><style>{STYLE}</style><body>
<small>COMMON GROUND　/　离线快照</small>
<h1>项目成果</h1><p>可引用 {count} / {len(cards)}</p>
{policy}
<p>仅反映导出时的状态。引用前请核对最新版本。</p>
{"".join(cards)}<footer>本页生成时的协作记录<br><small>{escape(events[-1]["time"])} · {escape(tip)}</small></footer></body></html>""".encode()


def pack(body):
    return PREFIX + hashlib.sha256(body).hexdigest().encode() + b" -->\n" + body


def same_publication(old, page):
    if old is None:
        return False
    # Only this final metadata section may differ. Task text is escaped.
    prefix, marker, _ = page.partition(b"\n")[2].rpartition(b"<footer>")
    prior, prior_marker, _ = old.partition(b"\n")[2].rpartition(b"<footer>")
    return bool(marker and prior_marker and prefix == prior)


def export(dest, items, *, branch=None, require_tip=False, require_current=False):
    if require_tip and not branch:
        raise ValueError("--require-tip 需要 --branch 指定本地分支")
    dest = Path(dest).absolute()
    selected = pins(items)
    if dest.suffix.lower() != ".html" or dest.is_symlink():
        raise ValueError("需要普通 HTML 文件")
    old = dest.read_bytes() if dest.exists() else None
    if old is not None and (
        not old.startswith(PREFIX) or pack(old.partition(b"\n")[2]) != old
    ):
        raise ValueError("保留手工文件，请换路径")
    remote, tip, events = cg.read()
    if not tip or not events:
        raise ValueError("未找到协作分支")
    revision = branch_head(branch)
    page = pack(
        render(
            selected,
            tip,
            events,
            datetime.now().astimezone(),
            revision,
            branch=branch,
            require_tip=require_tip,
            require_current=require_current,
        )
    )
    if same_publication(old, page):
        if (
            cg.read_tip() != (remote, tip)
            or branch_head(branch) != revision
            or dest.is_symlink()
            or dest.read_bytes() != old
        ):
            raise ValueError("版本或文件已变化，请重新导出")
        return
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
        tmp = Path(out.name)
    try:
        tmp.write_bytes(page)
        if cg.read_tip() != (remote, tip) or branch_head(branch) != revision:
            raise ValueError("协作版本已变化，请重新导出")
        if dest.is_symlink() or (dest.read_bytes() if dest.exists() else None) != old:
            raise ValueError("目标文件已变化")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=cg.ROOT, required=cg.PACKAGED)
    parser.add_argument("output", type=Path)
    parser.add_argument("--branch")
    parser.add_argument("--require-tip", action="store_true")
    parser.add_argument(
        "--require-current",
        action="store_true",
        help="隐藏本轮提交后有裁决或缺少提交记录的成果及其下游",
    )
    parser.add_argument("items", nargs="+")
    args = parser.parse_args()
    cg.ROOT = args.repo.resolve(strict=True)
    try:
        export(
            args.output,
            args.items,
            branch=args.branch,
            require_tip=args.require_tip,
            require_current=args.require_current,
        )
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(f"{exc}。未刷新，旧快照可能过时")
    print(args.output)
