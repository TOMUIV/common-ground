"""Check decisions on a linear coordination range or in a bare pre-receive hook."""

import argparse
import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import authority
import cg
import receive
from decide import require, unique

ORDINARY = {
    "new",
    "claim",
    "take",
    "progress",
    "handoff",
    "ask",
    "note",
    "submit",
    "return",
    "withdraw",
    "accept",
    "reopen",
}


def git(*args):
    return cg.git("--no-replace-objects", *args)


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def snapshot(oid):
    path = oid + ":events.jsonl"
    require(
        git("ls-tree", oid, "events.jsonl").startswith("100644 blob "),
        "需要普通事件文件",
    )
    require(int(git("cat-file", "-s", path)) <= 16 * 1024 * 1024, "事件记录超过 16 MiB")
    data = git("cat-file", "blob", path)
    return (
        [json.loads(row, object_pairs_hook=unique) for row in data.split("\n")]
        if data
        else []
    )


def ordinary(board, delta):
    for event in delta:
        key, action = event["id"], event["action"]
        previous = board.get(key)
        require(
            action in ORDINARY and (action == "new") == (previous is None),
            "未知或重复任务动作",
        )
        previous = previous or {}
        if action == "withdraw":
            expected = {
                **previous,
                "status": "open",
                "action": action,
                "author": event["author"],
                "time": event["time"],
                "note": event["note"],
            }
            expected.pop("inputSets", None)
            require(
                previous["status"] == "review"
                and cg.normalized(previous["owner"]) == cg.normalized(event["author"])
                and bool(event["note"].strip())
                and canonical(expected) == canonical(event),
                "无效撤回",
            )
        require(
            canonical(previous.get("decision")) == canonical(event.get("decision")),
            "普通记录改变了裁决",
        )
        if action == "ask":
            q = event.get("question")
            require(
                not previous.get("question")
                and isinstance(q, dict)
                and isinstance(q.get("text"), str)
                and q["text"].strip()
                and q.get("by") == event["author"]
                and q.get("time") == event["time"],
                "无效提问",
            )
        else:
            require(
                canonical(previous.get("question")) == canonical(event.get("question")),
                "普通记录改变了待决问题",
            )
        if action != "note":
            board[key] = event


def parents_of(oid):
    require(
        git("cat-file", "-t", oid) == "commit"
        and int(git("cat-file", "-s", oid)) <= 1500000,
        "提交类型或大小错误",
    )
    header, _, body = git("cat-file", "commit", oid).partition("\n\n")
    parents = [line[7:] for line in header.splitlines() if line.startswith("parent ")]
    require(all(authority.OID.fullmatch(x) for x in parents), "父版本无效")
    return parents, authority.MARKER in body


def outside_events(oid):
    return [
        row
        for row in git("ls-tree", "-z", oid).split("\0")
        if row.partition("\t")[2] != "events.jsonl"
    ]


def verify_receipt(first, oid, side, seen, before, delta):
    require(
        len(delta) == 1 and delta[0]["action"] in ("accept", "return"),
        "合并只能追加一条复核",
    )
    parents, proof = parents_of(side)
    require(
        len(parents) == 1 and parents[0] in seen and side not in seen and not proof,
        "回执须来自范围内的第一父链",
    )
    base = parents[0]
    require(
        outside_events(first) == outside_events(oid)
        and outside_events(base) == outside_events(side),
        "回执或合并涉及额外文件",
    )
    prior = snapshot(base)
    reviewed = snapshot(side)
    require(canonical(reviewed) == canonical(prior + delta), "回执原文与合并不符")
    event = delta[0]
    receive.replay(prior, reviewed, before, first, event["id"], event["author"])


def check_range(start, end, policy, *, allow_receipts=False):
    require(
        all(authority.OID.fullmatch(x) and x.strip("0") for x in (start, end))
        and len(start) == len(end),
        "需要已初始化分支的完整起止提交号",
    )
    require(
        git("cat-file", "-t", start) == "commit"
        and git("rev-parse", "--verify", start) == start,
        "需要完整可信起点",
    )
    chain = []
    cursor = end
    while cursor != start:
        require(len(chain) < 128, "单次最多检查 128 个提交")
        parents, proof = parents_of(cursor)
        require(
            len(parents) == 1 or (allow_receipts and len(parents) == 2 and not proof),
            "需要从可信起点延伸的单父历史",
        )
        chain.append((cursor, proof, parents))
        cursor = parents[0]
    before = snapshot(start)
    verified = 0
    resolutions = 0
    seen = {start}
    receipts = 0
    for oid, has_proof, parents in reversed(chain):
        after = snapshot(oid)
        require(
            len(after) > len(before)
            and canonical(after[: len(before)]) == canonical(before),
            "历史被改写或未追加事件",
        )
        delta = after[len(before) :]
        count = sum(e["action"] == "resolve" for e in delta)
        if len(parents) == 2:
            verify_receipt(parents[0], oid, parents[1], seen, before, delta)
            receipts += 1
        elif count or has_proof:
            raw, sig = authority.embedded(oid)
            actor = delta[0]["author"]
            packet = authority.authorize(policy, actor, raw, sig)
            with redirect_stdout(io.StringIO()):
                authority.audit(oid, packet, actor)
            verified += 1
            resolutions += count
        else:
            ordinary(cg.project(before), delta)
        before = after
        seen.add(oid)
    return dict(
        start=start,
        end=end,
        commits=len(chain),
        signed=verified,
        resolutions=resolutions,
        **({"receipts": receipts} if allow_receipts else {}),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--html", type=Path, help="核验通过后导出指定终点的离线看板")
    p.add_argument("--pre-receive", action="store_true")
    p.add_argument(
        "--allow-receipts",
        action="store_true",
        help="允许来自本段第一父链的单条离线复核合并",
    )
    a = p.parse_args()
    cg.ROOT = a.repo.resolve(strict=True)
    bare = git("rev-parse", "--is-bare-repository") == "true"
    root = git("rev-parse", "--absolute-git-dir" if bare else "--show-toplevel")
    require(Path(root).resolve(strict=True) == cg.ROOT, "请指定仓库顶层")
    if a.pre_receive:
        require(not a.html, "接收钩子不导出看板")
        require(bare and not a.since and not a.until, "接收检查只用于裸仓库")
        updates = []
        for line in sys.stdin.buffer:
            old, new, ref = line.rstrip(b"\r\n").split(b" ")
            if ref == cg.REF.encode():
                updates.append((old.decode("ascii"), new.decode("ascii")))
        if not updates:
            return
        require(len(updates) == 1, "重复协调分支")
        start, end = updates[0]
        require(git("rev-parse", "--verify", cg.REF) == start, "协调分支起点不匹配")
    else:
        require(a.since and a.until, "指定 --since 和 --until")
        start, end = a.since, a.until
    trusted = a.policy.resolve(strict=True)
    require(cg.ROOT not in trusted.parents, "授权表须放在仓库外")
    policy = authority.read(trusted)
    result = check_range(start, end, policy, allow_receipts=a.allow_receipts)
    require(policy == authority.read(trusted), "授权表已变化")
    if a.html:
        cg.export_board(a.html, end, snapshot(end), False, check=result)
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OSError,
        RecursionError,
        subprocess.TimeoutExpired,
    ) as exc:
        sys.exit(
            "协调记录核验失败 "
            + (
                str(exc)[:160]
                if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError)
                else type(exc).__name__
            )
        )
