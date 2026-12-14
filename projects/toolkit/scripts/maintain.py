"""Reconcile a registered project's two indexes. Never move user materials."""

import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from urllib.parse import quote

from layout import INDEX, safe, validate

MAP = "projects/_index.md"
BEGIN = "<!-- cg:modules "
END = "<!-- /cg:modules -->"
LIMIT = 262144


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(root, key):
    p = safe(root, key)
    if not p.exists():
        return None
    info = p.stat()
    if not p.is_file() or info.st_nlink != 1 or info.st_size > LIMIT:
        raise ValueError("需核对文件 " + key)
    data = p.read_bytes()
    if len(data) > LIMIT or b"\0" in data:
        raise ValueError("需核对内容 " + key)
    data.decode("utf8")
    return data


def render(old, modules, entries, previous):
    original = (old or b"").decode("utf8")
    nl = "\r\n" if "\r\n" in original else "\n"
    lines = []
    for name, path in sorted(modules.items()):
        entry = entries.get(name)
        if not entry:
            lines.append(f"- {name} · 入口待核对")
            continue
        target = quote(os.path.relpath(entry, "projects").replace("\\", "/"), safe="/")
        lines.append(f"- [{name}]({target})")
    body = nl.join(lines) + nl

    def checksum(s):
        return sha(s.replace("\r\n", "\n").encode())

    block = BEGIN + checksum(body) + " -->" + nl + body + END
    if BEGIN in original or END in original:
        match = re.search(
            re.escape(BEGIN) + r"([a-f0-9]{64}) -->\r?\n(.*?)" + re.escape(END),
            original,
            re.DOTALL,
        )
        if (
            not match
            or original.count(BEGIN) != 1
            or original.count(END) != 1
            or checksum(match[2]) != match[1]
        ):
            raise ValueError("生成段被编辑，请先保留手写内容并核对标记")
        text = original[: match.start()] + block + original[match.end() :]
    else:
        legacy = "# 模块\n\n" + "".join(f"- [{k}]({k}/README.md)\n" for k in previous)
        generated = original.replace("\r\n", "\n") == legacy and all(
            v == "projects/" + k for k, v in previous.items()
        )
        prefix = original + nl + nl if original and not generated else ""
        text = prefix + "## 当前模块" + nl + nl + block + nl
    return text.encode()


def plan(root, spec=None, purpose=None, enable=False):
    raw = read(root, INDEX)
    if raw is None:
        raise ValueError("先用 layout create 或 adopt 接入")
    obj = json.loads(raw)
    modules = dict(validate(obj["modules"]))
    if obj.get("version") != 1:
        raise ValueError("未知项目索引版本")
    old = dict(modules)
    changes = {}
    reads = {INDEX: raw, MAP: read(root, MAP)}
    issues = []
    entries = {}
    explicit = None
    if spec:
        explicit, sep, key = spec.partition("=")
        if not sep:
            key = modules.get(explicit, "projects/" + explicit)
        if explicit in modules and modules[explicit] != key:
            raise ValueError("不能自动改写原有映射")
        modules[explicit] = key
        validate(modules)
        path = safe(root, key)
        if not path.is_dir() and (
            path.exists() or sep or explicit in old or not purpose
        ):
            raise ValueError("目录缺失，新建时使用 --module 名称 --purpose 职责")
    if purpose and (
        not explicit
        or not purpose.strip()
        or len(purpose) > 300
        or not purpose.isprintable()
    ):
        raise ValueError("职责应为单行短文本并指定模块")
    parent = safe(root, "projects")
    candidates = {}
    if parent.is_dir() and not spec:
        for p in sorted(parent.iterdir()):
            name = p.name
            if name.startswith((".", "~")) or not p.is_dir():
                continue
            key = "projects/" + name
            if any(
                v.split("/")[0] == "projects" and (v == key or v.startswith(key + "/"))
                for v in modules.values()
            ):
                continue
            if (
                name.startswith("_")
                or name.lower()
                in {
                    "tmp",
                    "temp",
                    "node_modules",
                    "build",
                    "dist",
                    "cache",
                    "vendor",
                    "archive",
                    "scratch",
                }
                or name.endswith(("-temp", "-archive"))
            ):
                issues.append("跳过临时或历史目录 " + key)
                continue
            if name in modules:
                issues.append("名称已占用 " + key)
                continue
            try:
                validate({**modules, name: key})
                safe(root, key)
            except ValueError:
                issues.append("路径或仓库边界需核对 " + key)
                continue
            candidates[name] = key
    for name, key in [*modules.items(), *candidates.items()]:
        try:
            safe(root, key)
            for file in ("README.md", "README"):
                entry = key + "/" + file
                data = read(root, entry)
                reads[entry] = data
                if data is None:
                    continue
                if data.decode("utf-8-sig").strip():
                    entries[name] = entry
                    break
        except (OSError, ValueError):
            if name == explicit:
                raise
            issues.append("目录或说明需核对 " + key)
            continue
        if name == explicit and purpose:
            if name in entries:
                raise ValueError("已有说明，不能覆盖。省略 --purpose 后重新检查")
            entry = key + "/README.md"
            if reads[entry] is None and reads[key + "/README"] is not None:
                entry = key + "/README"
            changes[entry] = (
                f"# {name}\n\n{purpose.strip()}\n\n交接时说明输入版本、复现步骤和验收依据。\n".encode()
            )
            entries[name] = entry
        if name not in entries:
            if name == explicit:
                raise ValueError("请提供非空模块说明")
            issues.append("缺少模块说明 " + key)
        elif name in candidates:
            modules[name] = key
    validate(modules)
    if modules != old or (enable and obj.get("checkHandoff") is not True):
        obj["modules"] = modules
        if enable:
            obj["checkHandoff"] = True
        changes[INDEX] = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    new = render(reads[MAP], modules, entries, old)
    if new != reads[MAP]:
        changes[MAP] = new
    if any(len(b) > LIMIT for b in changes.values()):
        raise ValueError("索引过大")

    def hashes(files):
        return {k: sha(v) if v is not None else None for k, v in files.items()}

    token = sha(
        json.dumps(
            [str(root), hashes(reads), hashes(changes), issues], sort_keys=True
        ).encode()
    )
    return (
        {
            "added": sorted(modules.keys() - old.keys()),
            "checkHandoff": obj.get("checkHandoff") is True,
            "changes": list(changes),
            "review": issues,
            "token": token,
        },
        changes,
        reads,
    )


def put(root, key, data, previous):
    path = safe(root, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    safe(root, key)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, prefix=".cg-") as f:
        temp = Path(f.name)
        try:
            f.write(data)
        except BaseException:
            f.close()
            temp.unlink()
            raise
    try:
        if read(root, key) != previous:
            raise ValueError("文件已变，请重新预览")
        if previous is None:
            if os.name == "nt":
                os.rename(temp, path)
            else:
                os.link(temp, path)
        else:
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def reconcile(root, spec=None, purpose=None, apply=None, enable=False):
    if apply is None:
        return plan(root, spec, purpose, enable)[0]
    lock = safe(root, ".cg/maintain.lock")
    with lock.open("x") as handle:
        try:
            report, changes, reads = plan(root, spec, purpose, enable)
            if report["token"] != apply:
                raise ValueError("预览已失效，请重新检查")
            for key, data in changes.items():
                put(root, key, data, reads[key])
            report["applied"] = True
            return report
        finally:
            handle.close()
            lock.unlink()


def require_handoff(root, goal):
    """Check only the submitted module against the current working tree."""
    if not os.path.lexists(root / INDEX):
        return
    raw = read(root, INDEX)
    config = json.loads(raw)
    if not isinstance(config, dict) or not isinstance(
        config.get("checkHandoff", False), bool
    ):
        raise ValueError("Invalid project settings")  # noqa: TRY004
    if not config.get("checkHandoff"):
        return
    if os.path.lexists(root / ".cg/maintain.lock"):
        raise ValueError("维护中，请稍后重新核对")
    module, _, target = goal.partition("/")
    modules = config.get("modules")
    if config.get("version") != 1 or not isinstance(modules, dict):
        raise ValueError("Invalid module registry")
    try:
        validate(modules)
    except TypeError as exc:
        raise ValueError("Invalid module registry") from exc
    if not modules:
        raise ValueError("请先用 maintain 登记模块")
    if module not in modules or not target.strip():
        raise ValueError("需使用已登记的 模块名/交付物，请核对 maintain")
    key = modules[module]
    for name in ("README.md", "README"):
        entry = key + "/" + name
        data = read(root, entry)
        if data and data.decode("utf-8-sig").strip():
            break
    if not data or not data.decode("utf-8-sig").strip():
        raise ValueError("目标模块缺少说明，请用 maintain 核对")
    index = read(root, MAP) or b""
    # Validate the owned region without imposing a freeze on unrelated work.
    render(index, {}, {}, {})
    block = index.decode().partition(BEGIN)[2].partition(END)[0]
    link = quote(os.path.relpath(entry, "projects").replace("\\", "/"), safe="/")
    if f"- [{module}]({link})" not in block.splitlines():
        raise ValueError("模块入口已变化，请用 maintain 同步后再交付")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--module")
    p.add_argument("--purpose")
    p.add_argument("--enable-checks", action="store_true")
    p.add_argument("--apply", metavar="TOKEN")
    a = p.parse_args()
    try:
        if not a.repo.is_dir() or a.repo.absolute() != a.repo.resolve():
            raise ValueError("需要实际项目根目录")
        print(
            json.dumps(
                reconcile(
                    a.repo.resolve(), a.module, a.purpose, a.apply, a.enable_checks
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    except (KeyError, TypeError, ValueError, OSError) as e:
        p.error(str(e))
