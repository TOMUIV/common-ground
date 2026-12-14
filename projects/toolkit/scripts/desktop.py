"""A local, per-checkout summary for the Codex file panel."""

import hashlib
import os
import stat
import tempfile
import unicodedata
from pathlib import Path


def literal(value, limit=54):
    # Only code spans contain user data. Disable link, HTML and table syntax.
    text = "".join(
        c if c.isprintable() and not unicodedata.category(c).startswith("C") else " "
        for c in str(value)
    ).replace(chr(96), "′").replace("|", "¦").strip()
    return chr(96) + (text[:limit] or "—") + chr(96)


def render(data):
    lines = ["# Common Ground", "", literal(data["project"]), ""]
    if data["state"] != "snapshot":
        lines.extend(["仅有本地索引或未找到协作快照。团队状态未知。", ""])
        lines.extend("- " + literal(m) for m in data["modules"][:16])
        return "\n".join(lines)
    counts = data["projectCounts"]
    lines += [
        "| 在领成员 | 待决策 | 风险 | 待复核 |",
        "| --- | --- | --- | --- |",
        f"| {data['holding']} | {counts['decisions']} | {counts['risks']} | {counts['review']} |",
        "",
        "本地快照 " + literal(data["time"]) + " · " + literal(data["tip"][:9]),
        "",
    ]
    tasks = data["tasks"]
    for heading, rows in (
        ("需要关注", [t for t in tasks if t["id"] in data["attention"]]),
        ("进行中", [t for t in tasks if t["status"] == "active" and t["id"] not in data["attention"]]),
        ("最近验收", [t for t in tasks if t["id"] in data["accepted"]][:3]),
    ):
        if not rows:
            continue
        lines += ["## " + heading, ""]
        for t in rows[:5]:
            who = t.get("owner") if t["status"] != "open" else None
            label = data["attention"].get(t["id"])
            lines.append("- " + (label + " · " if label else "") +
                         literal(t["id"]) + " " + literal(t["goal"]) +
                         (" · " + literal(who) if who else ""))
        if len(rows) > 5:
            lines.append(f"- 另有 {len(rows)-5} 项")
        lines.append("")
    lines.append(f"已验收 {len(data['accepted'])} 项 · 在领按未过期署名去重。")
    return "\n".join(lines)


def location(root):
    key = hashlib.sha256(os.fsencode(os.path.normcase(root.resolve()))).hexdigest()[:24]
    return Path.home() / ".common-ground" / key / "Common Ground.md"


def publish(root, data, create=False):
    dest = location(root)
    for folder in (dest.parent.parent, dest.parent):
        if create:
            folder.mkdir(exist_ok=True, mode=0o700)
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
            raise ValueError("Invalid summary directory")
    body = (render(data) + "\n").encode()
    payload = body + b"\n<!-- cg-summary " + hashlib.sha256(body).hexdigest().encode() + b" -->\n"
    old = None
    if os.path.lexists(dest):
        info = dest.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 131072
                or getattr(info, "st_file_attributes", 0) & 1024):
            raise ValueError("Invalid summary file")
        old = dest.read_bytes()
        content, sep, trailer = old.rpartition(b"\n<!-- cg-summary ")
        if not sep or trailer != hashlib.sha256(content).hexdigest().encode() + b" -->\n":
            raise ValueError("Preserve edited summary")
    elif not create:
        return None
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(payload)
        if old is not None:
            if dest.read_bytes() != old:
                raise ValueError("Summary changed")
            os.replace(tmp, dest)
        elif os.name == "nt":
            os.rename(tmp, dest)
        else:
            os.link(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest
