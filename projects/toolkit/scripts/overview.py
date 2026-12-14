"""Render local snapshots. Never interpolate user-controlled markup."""

import json
import os
import tempfile
from pathlib import Path


def render(data, *, live=False):
    path = Path(__file__).with_name("overview.html")
    if hasattr(__loader__, "archive"):
        template = __loader__.get_data(str(path)).decode("utf8")
    else:
        template = path.read_text(encoding="utf8")
    if live:
        template = template.replace(
            "default-src 'none';", "default-src 'none'; connect-src 'self';", 1
        )
        template = template.replace("/*LIVE*/false", "true", 1)
    raw = (
        json.dumps(data, ensure_ascii=False)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    marker = (
        "<!-- Common Ground live -->" if live else "<!-- Common Ground snapshot -->"
    )
    return template.replace("<!--TEMPLATE-->", marker, 1).replace("<!--DATA-->", raw, 1)


def export(dest, data):
    dest = Path(dest).absolute()
    if dest.suffix.lower() != ".html" or dest.is_symlink():
        raise ValueError("需要普通 HTML 文件")
    if dest.exists():
        with dest.open("rb") as f:
            if not f.readline(120).startswith(
                b"<!doctype html><!-- Common Ground snapshot -->"
            ):
                raise ValueError("保留现有文件，请换路径")
    doc = render(data)
    with tempfile.NamedTemporaryFile(
        dir=dest.parent, delete=False, mode="w", encoding="utf8"
    ) as stream:
        stream.write(doc)
    try:
        os.replace(stream.name, dest)
    finally:
        Path(stream.name).unlink(missing_ok=True)
