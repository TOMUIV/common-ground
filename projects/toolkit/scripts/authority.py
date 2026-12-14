"""Verify detached OpenSSH signatures before publishing or auditing decisions."""

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import cg
from decide import parse, plan, require, unique

NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MARKER = "CG-Decision-v1: "


def envelope(raw, sig):
    require(
        re.fullmatch(
            rb"-----BEGIN SSH SIGNATURE-----\r?\n[A-Za-z0-9+/=\r\n]+-----END SSH SIGNATURE-----(?:\r?\n)?",
            sig,
        ),
        "仅允许一份 SSH 签名",
    )
    return MARKER + ".".join(base64.b64encode(x).decode("ascii") for x in (raw, sig))


def embedded(commit):
    require(OID.fullmatch(commit), "需要完整提交号")
    require(
        int(cg.git("--no-replace-objects", "cat-file", "-s", commit)) <= 1500000,
        "提交说明过大",
    )
    obj = cg.git("--no-replace-objects", "cat-file", "commit", commit)
    lines = obj.partition("\n\n")[2].split("\n")
    found = [line for line in lines if line.startswith(MARKER)]
    require(len(found) == 1 and found[0] == lines[-1], "缺少唯一的随附签名答复")
    parts = found[0][len(MARKER) :].split(".")
    require(len(parts) == 2, "随附答复格式错误")
    raw, sig = (base64.b64decode(part, validate=True) for part in parts)
    require(
        0 < len(raw) <= 1048576
        and 0 < len(sig) <= 16384
        and envelope(raw, sig) == found[0],
        "随附答复长度或编码错误",
    )
    return raw, sig


def read(path, limit=1048576):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit, "文件为空或过大")
    return data


def authorize(policy, actor, raw, signature):
    rules = json.loads(policy.decode("utf-8-sig"), object_pairs_hook=unique)
    require(
        type(rules) is dict
        and set(rules) == {"project", "members"}
        and type(rules["project"]) is str
        and NAME.fullmatch(rules["project"])
        and type(rules["members"]) is dict
        and NAME.fullmatch(actor),
        "无效授权表或署名",
    )
    member = rules["members"].get(actor)
    require(
        type(member) is dict
        and set(member) == {"key", "tasks"}
        and type(member["key"]) is str
        and re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]{68}", member["key"])
        and type(member["tasks"]) is list
        and all(type(k) is str for k in member["tasks"]),
        "成员未授权或公钥格式错误",
    )
    namespace = "cg.v1." + rules["project"] + "." + actor
    with tempfile.TemporaryDirectory() as directory:
        allowed = Path(directory) / "allowed"
        sig = Path(directory) / "signature"
        allowed.write_bytes(("signer " + member["key"] + "\n").encode("ascii"))
        sig.write_bytes(signature)
        result = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-I",
                "signer",
                "-n",
                namespace,
                "-f",
                str(allowed),
                "-s",
                str(sig),
            ],
            input=raw,
            capture_output=True,
            timeout=15,
        )
        require(result.returncode == 0, "签名与项目、署名、公钥或答复不匹配")
    packet = parse(raw, actor)
    require(OID.fullmatch(packet["tip"]), "需要完整协调提交号")
    for row in packet["answers"]:
        require(
            type(row) is dict and row.get("task") in member["tasks"],
            "答复含未授权的任务",
        )
    return packet


def audit(commit, packet, actor):
    require(OID.fullmatch(commit), "需要完整提交号")

    def git(*args):
        return cg.git("--no-replace-objects", *args)

    parent = packet["tip"]
    headers = git("cat-file", "commit", commit).split("\n\n", 1)[0].splitlines()
    require(
        git("cat-file", "-t", commit) == "commit"
        and [h for h in headers if h.startswith("parent ")] == ["parent " + parent],
        "提交父版本不匹配",
    )

    def other_entries(oid):
        # Compare tree objects independently of diff and submodule settings.
        rows = git("ls-tree", "-z", oid).split("\0")
        records = [row for row in rows if row.partition("\t")[2] == "events.jsonl"]
        require(
            len(records) == 1 and records[0].startswith("100644 blob "),
            "需要普通事件文件",
        )
        rows.remove(records[0])
        return rows

    require(other_entries(parent) == other_entries(commit), "变更范围不匹配")
    # cg.load_events uses git --no-replace-objects cat-file for both blobs.
    before = cg.load_events(parent)
    after = cg.load_events(commit)
    require(len(after) == len(before) + len(packet["answers"]), "记录条数不匹配")
    stamp = after[-1].get("time")
    require(type(stamp) is str, "缺少记录时间")
    t = datetime.fromisoformat(stamp)
    require(t.tzinfo is not None, "需要时区")
    expected = before + plan(packet, actor, before, len(before), t)
    require(
        json.dumps(expected, sort_keys=True) == json.dumps(after, sort_keys=True),
        "实际记录与授权答复不符",
    )
    print("签名与指定提交的答复一致", actor, commit)
    return commit


def run(repo, file, signature, policy, actor, *, apply=None, commit=None, embed=False):
    cg.ROOT = Path(repo).resolve(strict=True)
    require(
        Path(cg.git("rev-parse", "--show-toplevel")).resolve(strict=True) == cg.ROOT,
        "请选择工作树顶层",
    )
    trusted = Path(policy).resolve(strict=True)
    require(cg.ROOT not in trusted.parents, "请使用仓库外的可信授权表")
    require(not (embed and commit is not None), "复查时无需 --embed")
    if file is None and signature is None and commit is not None:
        raw, sig = embedded(commit)
    else:
        require(file is not None and signature is not None, "答复与签名必须一起提供")
        raw = read(file)
        sig = read(signature, 16384)
    config = read(trusted)
    packet = authorize(config, actor, raw, sig)
    if commit is not None:
        require(apply is None, "不能同时核验和写入")
        return audit(commit, packet, actor)
    require(
        cg.git("symbolic-ref", "-q", "HEAD", optional=True) != cg.REF,
        "请选择开发仓库根目录",
    )
    original = cg.endpoint()
    remote, tip, events = cg.read()
    require(
        bool(original) == remote and tip == packet["tip"],
        "协调分支变化，请更新答复并重新签名",
    )
    planned = plan(
        packet, actor, events, len(events), datetime.now(timezone.utc).astimezone()
    )
    fields = [
        str(cg.ROOT),
        original,
        tip,
        actor,
        *[hashlib.sha256(x).hexdigest() for x in (config, raw, sig)],
    ]
    proof = None
    if embed:
        proof = envelope(raw, sig)
        fields.append("embed-v1")
        print(
            "将答复原件和签名写入 Git 提交说明。能读取历史的成员均可获取，编码不保密。"
        )
    digest = hashlib.sha256(json.dumps(fields).encode()).hexdigest()
    print("推送到 origin" if remote else "本地写入", cg.ROOT, actor, tip)
    print(json.dumps(packet["answers"], ensure_ascii=False))
    if apply is None:
        print("签名通过。核对范围和内容后追加 --apply", digest)
        return digest
    require(
        apply == digest and cg.endpoint() == original and config == read(trusted),
        "预览已变化",
    )
    rev = cg.save(remote, tip, events + planned, proof=proof)
    print("已写入", rev)
    return rev


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path, nargs="?")
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--signature", type=Path)
    p.add_argument(
        "--embed",
        action="store_true",
        help="将答复原件和签名写入 Git 提交说明，所有历史读者可见",
    )
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("--by", required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--apply")
    mode.add_argument("--commit")
    a = p.parse_args()
    try:
        run(
            a.repo,
            a.file,
            a.signature,
            a.policy,
            a.by,
            apply=a.apply,
            commit=a.commit,
            embed=a.embed,
        )
    except (ValueError, OSError, subprocess.TimeoutExpired, RecursionError) as err:
        sys.exit(str(err))
