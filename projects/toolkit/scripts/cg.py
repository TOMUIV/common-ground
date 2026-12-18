"""Common Ground 0.12. One Git ref per team. Standard library only."""

import argparse
import hashlib
import json
import re
import secrets
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

PACKAGED = hasattr(__loader__, "archive")
ROOT = Path.cwd() if PACKAGED else Path(__file__).resolve().parents[3]
REF = "refs/heads/coordination"


def git(*args, data=None, optional=False):
    p = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        input=data,
        timeout=30,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if p.returncode and not optional:
        raise ValueError(p.stderr.decode("utf8", "replace").strip())
    return p.stdout.decode("utf8").strip() if p.returncode == 0 else ""


def bootstrap():
    if git("rev-parse", "--verify", REF, optional=True):
        raise ValueError("本地协调分支已存在")
    if "origin" in git("remote").splitlines() and git(
        "ls-remote", "--heads", "origin", REF
    ):
        raise ValueError("远端已有协调分支，请直接使用 board")
    blob = git("hash-object", "-w", "--stdin", data=b"")
    tree = git("mktree", data=f"100644 blob {blob}\tevents.jsonl\n".encode())
    tip = git("commit-tree", tree, "-m", "Initialize Common Ground")
    git("update-ref", REF, tip, "0" * len(tip))
    print("已建立本地协调分支", tip)
    if "origin" in git("remote").splitlines():
        print("共享前经授权运行 git push origin coordination")


def load_events(tip):
    if not tip:
        return []
    data = git("--no-replace-objects", "cat-file", "blob", tip + ":events.jsonl")
    return [json.loads(row) for row in data.split("\n")] if data else []


def read_tip():
    remote = "origin" in git("remote").splitlines()
    if remote:
        if git("rev-parse", "--is-bare-repository") == "true":
            raise ValueError(
                "裸仓库含 origin，拒绝从这里连接上游。请在独立工作副本运行。"
            )
        tracking = "refs/remotes/origin/coordination"
        git(
            "fetch",
            "-q",
            "--no-tags",
            "--no-write-fetch-head",
            "origin",
            REF + ":" + tracking,
        )
        tip = git("rev-parse", tracking)
        local = git("rev-parse", "--verify", REF, optional=True)
        if local and git("merge-base", local, tip) != local:
            raise ValueError("本地协调记录与远端分叉，请先核对")
    else:
        tip = git("rev-parse", "--verify", REF, optional=True)
    return remote, tip


def read():
    remote, tip = read_tip()
    return remote, tip, load_events(tip)


LIMIT = 1024 * 1024


def fingerprint(content):
    if len(content) > LIMIT:
        raise ValueError("附件上限 1 MiB，较大成果请引用版本库")
    return "sha256:" + hashlib.sha256(content).hexdigest()


def retrieve(tip, evidence):
    if not re.fullmatch("sha256:[0-9a-f]{64}", evidence):
        raise ValueError("需要仓内附件摘要")
    path = tip + ":files/" + evidence[7:]
    if int(git("cat-file", "-s", path)) > LIMIT:
        raise ValueError("附件过大")
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "blob", path],
        capture_output=True,
        timeout=30,
        check=False,
    )
    if proc.returncode or fingerprint(proc.stdout) != evidence:
        raise ValueError("附件内容与记录不符")
    return proc.stdout


class PublicationError(ValueError):
    def __init__(self, commit):
        super().__init__("写入未确认，核对协调历史 " + commit)
        self.commit = commit


def save(remote, tip, events, content=None, *, receipt=None, proof=None):
    data = "".join(
        json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in events
    )
    # Keep JSONL readable by older clients that split on Unicode separators.
    data = (
        data.replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
        .replace("\u0085", "\\u0085")
    )
    blob = git("hash-object", "-w", "--stdin", data=data.encode())
    root = f"100644 blob {blob}\tevents.jsonl\n"
    files = git("rev-parse", "--verify", tip + ":files", optional=True) if tip else ""
    if content is not None:
        digest = fingerprint(content)
        if events[-1]["action"] != "submit" or events[-1]["evidence"] != digest:
            raise ValueError("提交内容不符")
        oid = git("hash-object", "-w", "--stdin", data=content)
        entries = git("ls-tree", files).splitlines() if files else []
        entry = f"100644 blob {oid}\t{digest[7:]}"
        if entry not in entries:
            entries.append(entry)
        files = git("mktree", data=("\n".join(entries) + "\n").encode())
    elif events[-1]["action"] in ("submit", "accept") and events[-1][
        "evidence"
    ].startswith("sha256:"):
        retrieve(tip, events[-1]["evidence"])
    if files:
        root += f"040000 tree {files}\tfiles\n"
    tree = git("mktree", data=root.encode())
    message = (
        events[-1]["id"]
        + " "
        + events[-1]["action"]
        + "\n\nAttempt: "
        + secrets.token_hex(16)
    )
    if proof is not None:
        message += "\n\n" + proof
    commit = git(
        "commit-tree",
        tree,
        *(["-p", tip] if tip else []),
        *(["-p", receipt] if receipt else []),
        "-F",
        "-",
        data=(message + "\n").encode(),
    )
    try:
        if remote:
            git("push", "origin", commit + ":" + REF)
        else:
            git("update-ref", REF, commit, tip or "0" * len(commit))
    except (ValueError, subprocess.TimeoutExpired) as exc:
        raise PublicationError(commit) from exc
    try:
        if (ROOT / ".git/cg-local/status.json").is_file():
            from types import SimpleNamespace
            from mirror import refresh

            refresh(SimpleNamespace(ROOT=ROOT, REF=REF, git=git,
                                    board_data=board_data, load_events=load_events))
    except Exception:
        print("协作已写入，看板可能过期。请用 mirror 复查。", file=sys.stderr)
    try:
        import desktop
        if desktop.location(ROOT).is_file():
            import panel
            desktop.publish(ROOT, panel.report(ROOT, desktop=True))
    except Exception:
        print("协作已写入，右侧本地摘要可能过期；仅在需要更新该视图时按需用 panel --desktop 刷新一次。", file=sys.stderr)
    return commit


def endpoint():
    if "origin" not in git("remote").splitlines():
        return None
    fetch = git("remote", "get-url", "--all", "origin")
    push = git("remote", "get-url", "--all", "--push", "origin")
    if not fetch or "\n" in fetch or fetch != push:
        raise ValueError("需使用唯一且读写一致的 origin")
    return fetch


def field_types(spec):
    types = {"int": int, "str": str, "bool": bool}
    fields = {}
    for entry in spec.split(","):
        key, _, kind = entry.partition("=")
        if (
            not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,47}", key)
            or kind not in types
            or key in fields
            or len(fields) >= 32
        ):
            raise ValueError(
                "JSON 字段最多 32 个，键名须为不同的 ASCII 标识符，示例 yuan=int,end=str,ok=bool"
            )
        fields[key] = types[kind]
    return fields


def check_json(spec, data):
    fields = field_types(spec)

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("重复键")
        return obj

    try:
        if data is None:
            raise ValueError("缺少附件")
        obj = json.loads(data.decode("utf8"), object_pairs_hook=unique)
        if not isinstance(obj, dict) or obj.keys() != fields.keys():
            raise ValueError("字段不匹配")
        for k, kind in fields.items():
            if type(obj[k]) is not kind:
                raise ValueError("字段类型错误")
            if kind is str:
                obj[k].encode("utf8")
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"需要 UTF-8 JSON 对象附件，字段须严格匹配 {spec}。不可增减或重复键，检查值类型。"
        ) from exc


def publish(
    snapshot, args, content=None, *, attempts=6, guard=None, include_board=False
):
    """Retry only unrelated appends. Never replay after an ambiguous publication."""
    remote, tip, events = snapshot
    original = endpoint()
    if bool(original) != remote:
        raise ValueError("远端已变化，请刷新")
    affected = set()
    board = project(events)
    pending = [args.id, *(getattr(args, "needs", None) or [])]
    while pending:
        key = pending.pop()
        if key not in affected:
            affected.add(key)
            pending.extend(board.get(key, {}).get("needs", []))

    def check_updates(current, start):
        if any(e["id"] in affected for e in current[start:]):
            raise ValueError("本任务或依赖已有新记录，请刷新后判断")

    if args.action == "take":
        since = getattr(args, "since", None)
        if not since:
            raise ValueError(
                "请先用 board --json 核查接管，再用 --since 指定当时的完整 tip"
            )
        check_updates(events, checkpoint(tip, events, since))
    deadline = time.monotonic() + 45
    for i in range(attempts):
        if guard:
            guard()
        if i and endpoint() != original:
            raise ValueError("远端已变化，请刷新")
        if time.monotonic() >= deadline:
            break
        event = change(board, args, datetime.now(timezone.utc).astimezone())
        if args.action in ("submit", "accept"):
            from maintain import require_handoff

            require_handoff(ROOT, event["goal"])
        if "json_fields" in event and args.action in ("submit", "accept"):
            data = (
                content if args.action == "submit" else retrieve(tip, event["evidence"])
            )
            check_json(event["json_fields"], data)
        try:
            rev = save(remote, tip, events + [event], content)
            return published(rev, event, board, include_board)
        except PublicationError as error:
            if endpoint() != original:
                raise
            try:
                mode, newtip, current = read()
                if mode != remote or not newtip or newtip == tip:
                    raise error
                if (
                    git("merge-base", error.commit, newtip, optional=True)
                    == error.commit
                ):
                    return published(error.commit, event, board, include_board)
                if (
                    not tip
                    or git("merge-base", tip, newtip) != tip
                    or current[: len(events)] != events
                    or len(current) <= len(events)
                ):
                    raise error
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                if exc is error:
                    raise
                raise error from exc
            # The prefix was verified above. Check each new suffix before retry.
            check_updates(current, len(events))
            if isinstance(error.__cause__, subprocess.TimeoutExpired):
                raise
            tip, events, board = newtip, current, project(current)
            if i + 1 < attempts:
                time.sleep(secrets.randbelow(min(1000, 100 * 2**i)) / 1000)
    raise ValueError("并发写入频繁，停止重试，请刷新")


def published(rev, event, prior, include_board):
    if not include_board:
        return rev, event
    # The successful attempt may have rebased on unrelated updates.
    board = prior.copy()
    if event["action"] != "note":
        board[event["id"]] = event
    return rev, event, board


def stamp(t):
    return t.isoformat(timespec="seconds")


def state(e, t):
    if e["status"] == "active":
        if t >= datetime.fromisoformat(e["expires"]):
            return "核查接管"
        if t >= datetime.fromisoformat(e["check"]):
            return "待确认"
    return e["status"]


def project(events):
    """Project immutable records, including records written before 0.4."""
    board = {}
    for e in events:
        if e["action"] == "note":
            continue
        task = e["id"]
        brief = board.get(task, {}).get("brief", e.get("brief", e["note"]))
        board[task] = dict(e, brief=brief)
    return board


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def blockers(board, task):
    """Check the exact upstream revisions used at claim time, including ancestors."""
    waiting = set()
    seen = set()
    pending = [task]
    while pending:
        e = pending.pop()
        if e["id"] in seen:
            continue
        seen.add(e["id"])
        for key in e.get("needs", []):
            upstream = board.get(key)
            if not upstream or upstream["status"] != "done" or upstream.get("question"):
                waiting.add(key)
            else:
                if (
                    e["status"] != "open"
                    and e.get("pins", {}).get(key) != upstream["epoch"]
                ):
                    waiting.add(key)
                pending.append(upstream)
    return sorted(waiting)


def change(board, a, t):
    k = a.id
    old = board.get(k)
    if not k or not a.by or not a.note or not a.by.strip() or not a.note.strip():
        raise ValueError("需要任务、署名和说明")
    action = a.action
    if action == "new":
        if not re.fullmatch(r"[\w.-]{1,64}", k):
            raise ValueError("任务号仅允许字母、数字、点、横线和下划线")
        if (
            old
            or not a.goal
            or not normalized(a.goal)
            or any(normalized(x["goal"]) == normalized(a.goal) for x in board.values())
        ):
            raise ValueError("目标缺失或重复")
        needs = list(dict.fromkeys(getattr(a, "needs", None) or []))
        if any(x not in board for x in needs):
            raise ValueError("只能依赖已存在的任务")
        e = dict(
            id=k,
            status="open",
            goal=a.goal,
            owner="",
            epoch=0,
            base="",
            evidence="",
            needs=needs,
        )
        if getattr(a, "required_base", None) is not None:
            if not a.required_base.strip():
                raise ValueError("输入版本不能为空")
            e["required_base"] = a.required_base
        if getattr(a, "json_fields", None) is not None:
            field_types(a.json_fields)
            e["json_fields"] = a.json_fields
    else:
        if not old:
            raise ValueError("未知任务")
        e = old.copy()
        if a.epoch != e["epoch"]:
            raise ValueError("轮次变化，请刷新")
        active = e["status"] == "active"
        if e.get("question") and action in ("submit", "accept"):
            raise ValueError("先解决待决策事项")
        expired = active and state(e, t) == "核查接管"
        if action in ("claim", "take", "submit", "accept", "progress"):
            waiting = blockers(
                board, {**e, "status": "open"} if action == "take" else e
            )
            if waiting:
                raise ValueError("依赖未验收或版本失效 " + ",".join(waiting))
        if action in ("claim", "take"):
            if action == "claim" and e["status"] != "open":
                raise ValueError("不可认领")
            if action == "take" and not (expired and a.checked):
                raise ValueError("先核查过期、交接和在途作业")
            if not a.base:
                raise ValueError("注明输入版本")
            if e.get("required_base") and a.base != e["required_base"]:
                raise ValueError("请使用指定输入版本 " + e["required_base"])
            if e.get("evidence"):
                e["previous"] = {
                    "evidence": e["evidence"],
                    "epoch": e["epoch"],
                    "base": e["base"],
                }
            e.pop("inputSets", None)
            e.update(
                status="active",
                owner=a.by,
                epoch=a.epoch + 1,
                base=a.base,
                evidence="",
                pins={k: board[k]["epoch"] for k in e.get("needs", [])},
            )
        elif action == "withdraw":
            if (
                e["status"] != "review"
                or normalized(e["owner"]) != normalized(a.by)
                or (a.base, a.evidence) != (e["base"], e["evidence"])
            ):
                raise ValueError("仅提交者可撤回当前待审候选")
            e["status"] = "open"
            e.pop("inputSets", None)
        elif action in ("accept", "return", "reopen"):
            if (
                e["status"] != ("done" if action == "reopen" else "review")
                or normalized(a.by) == normalized(e["owner"])
                or not a.checked
                or a.base != e["base"]
                or a.evidence != e["evidence"]
            ):
                raise ValueError("独立复核输入与候选")
            e["status"] = "done" if action == "accept" else "open"
            if action != "accept":
                e.pop("inputSets", None)
            if action == "reopen":
                e.pop("required_base", None)
                if getattr(a, "next_base", None):
                    e["required_base"] = a.next_base
        elif action in ("ask", "resolve"):
            if action == "ask":
                if e.get("question"):
                    raise ValueError("已有待决策事项")
                e["question"] = {"by": a.by, "text": a.note, "time": stamp(t)}
            else:
                if not e.get("question") or not a.checked:
                    raise ValueError("需要待决策事项及授权确认")
                if getattr(a, "question", None) != e["question"]["text"]:
                    raise ValueError("请核对当前问题原文")
                e["decision"] = {
                    **e.pop("question"),
                    "answer": a.note,
                    "decidedBy": a.by,
                    "decidedAt": stamp(t),
                }
            return dict(e, action=action, author=a.by, time=stamp(t))
        elif action == "note":
            return dict(e, action=action, author=a.by, time=stamp(t), message=a.note)
        else:
            if action not in ("submit", "handoff", "progress"):
                raise ValueError("未知操作")
            if not active or expired or e["owner"] != a.by:
                raise ValueError("无有效认领")
            if action == "handoff":
                e["status"] = "open"
            if action == "submit":
                if not a.evidence or a.base != e["base"]:
                    raise ValueError("核对输入与证据")
                e.update(status="review", evidence=a.evidence)
                e.pop("inputSets", None)
                if getattr(a, "input_sets", None):
                    e["inputSets"] = dict(a.input_sets)
    if action in ("claim", "take", "progress"):
        if not 0 < a.check < a.ttl:
            raise ValueError("复查时间须早于到期时间")
        e.update(
            check=stamp(t + timedelta(minutes=a.check)),
            expires=stamp(t + timedelta(minutes=a.ttl)),
        )
    if e["status"] != "active":
        for key in ("check", "expires"):
            e.pop(key, None)
    return dict(e, action=action, author=a.by, time=stamp(t), note=a.note)


def view(board, e, now):
    waiting = blockers(board, e)
    return dict(
        e,
        display=state(e, now),
        blocked=waiting,
        usable=e["status"] == "done" and not waiting and not e.get("question"),
        assigned=e["status"] == "active" and state(e, now) != "核查接管",
    )


def checkpoint(tip, events, since):
    if since is None:
        return 0
    if not tip or len(since) != len(tip) or not re.fullmatch("[0-9a-f]+", since):
        raise ValueError("请用本仓完整协调提交号")
    if since == tip:
        return len(events)
    if git("merge-base", since, tip, optional=True) != since:
        raise ValueError("检查点不属于当前历史，请从头核对")
    prior = load_events(since)
    if events[: len(prior)] != prior:
        raise ValueError("历史已改写，请从头核对")
    return len(prior)


def inbox(events, board, actor, now, start):
    """Project personal actions without writing read receipts or assuming a scheduler."""
    who = normalized(actor)
    if not who:
        raise ValueError("需要成员署名")
    accepted = {}
    last = {}
    outgoing = set()
    changed = {}
    resolved = {}
    claimed = {}
    before = project(events[:start]) if 0 < start < len(events) else {}
    for i, e in enumerate(events):
        prev = last.get(e["id"])
        if e["action"] in ("claim", "take"):
            claimed[e["id"]] = i
        if i >= start and e["action"] == "resolve":
            resolved.setdefault(e["id"], []).append((i, e))
        if (
            i >= start
            and prev
            and e["action"] in ("claim", "take")
            and normalized(prev["owner"]) == who
            and normalized(e["owner"]) != who
        ):
            outgoing.add(i)
        if e["action"] != "note":
            last[e["id"]] = e
        if e["action"] == "accept":
            accepted[e["id"]] = normalized(e["author"])
        if i >= start and normalized(e["author"]) != who:
            changed.setdefault(e["id"], []).append((i, e))
    rows = []
    for k, e in board.items():
        own = normalized(e["owner"]) == who
        reviewer = accepted.get(k) == who and e["status"] == "done"
        asker = normalized(e.get("question", {}).get("by", "")) == who
        updates = [
            m
            for i, m in changed.get(k, [])
            if i in outgoing
            or (
                m["action"] == "note"
                and normalized(m.get("question", {}).get("by", "")) == who
            )
            or (m["action"] == "resolve" and normalized(m["decision"]["by"]) == who)
            or (
                (own or reviewer)
                and m["action"]
                in ("note", "ask", "resolve", "return", "accept", "reopen")
            )
        ]
        if not (own or reviewer or asker or updates):
            continue
        upstream = []
        if (
            resolved
            and (own or reviewer)
            and e["status"] in ("active", "review", "done")
        ):
            pending = list(e.get("needs", []))
            seen = {k}
            while pending:
                dep = pending.pop()
                if dep in seen or dep not in board:
                    continue
                seen.add(dep)
                pending.extend(board[dep].get("needs", []))
                decisions = [
                    m
                    for i, m in resolved.get(dep, [])
                    if i > claimed.get(k, -1) and m["epoch"] == board[dep]["epoch"]
                ]
                if decisions:
                    latest = decisions[-1]
                    answer = latest["decision"]["answer"]
                    upstream.append(
                        dict(
                            task=dep,
                            epoch=latest["epoch"],
                            count=len(decisions),
                            author=latest["author"],
                            time=latest["time"],
                            answer=answer[:200],
                            truncated=len(answer) > 200,
                        )
                    )
            upstream.sort(key=lambda item: item["task"])
        blocked = blockers(board, e)
        sources = [
            dict(
                task=b,
                epoch=board[b]["epoch"],
                status=board[b]["status"],
                base=board[b].get("required_base") or board[b]["base"],
                question=board[b].get("question"),
                note=board[b]["note"],
            )
            for b in blocked
            if b in board
        ]
        reasons = []
        display = state(e, now)
        if own and display == "核查接管":
            reasons.append("expired")
        if e.get("question") and (own or reviewer or asker):
            reasons.append("decision-pending")
        if blocked and (own or reviewer):
            reasons.append(
                {
                    "active": "pause",
                    "review": "hold-review",
                    "done": "hold-release",
                    "open": "wait",
                }[e["status"]]
            )
        if own and not blocked and not e.get("question") and display == "待确认":
            reasons.append("check")
        if own and display == "active" and not blocked and not e.get("question"):
            old = before.get(k)
            if start == 0:
                reasons.append("active")
            elif (
                old
                and old["epoch"] == e["epoch"]
                and old["status"] == "active"
                and (old.get("question") or blockers(before, old))
            ):
                reasons.append("resumed")
        if (
            own
            and e["status"] == "open"
            and not blocked
            and not e.get("question")
            and e.get("evidence")
        ):
            reasons.append("rework")
        if upstream and start and not reasons:
            reasons.append("upstream-decision")
        if not reasons and not updates:
            continue
        rows.append(
            dict(
                task=k,
                epoch=e["epoch"],
                goal=e["goal"],
                status=e["status"],
                owner=e["owner"],
                role="owner"
                if own
                else "reviewer"
                if reviewer
                else "former-owner"
                if any(m["action"] in ("take", "claim") for m in updates)
                else "requester",
                reasons=reasons,
                **({"upstreamDecisions": upstream} if upstream else {}),
                sources=sources,
                needs=e.get("needs", []),
                question=e.get("question"),
                changes=len(updates),
                recent=[
                    dict(
                        op=m["action"],
                        author=m["author"],
                        epoch=m["epoch"],
                        text=m.get("message")
                        or (
                            m.get("decision", {}).get("answer")
                            if m["action"] == "resolve"
                            else m.get("question", {}).get("text")
                            if m["action"] == "ask"
                            else m["note"]
                        ),
                    )
                    for m in updates[-3:]
                ],
            )
        )
    return sorted(rows, key=lambda r: (not r["reasons"], r["task"]))


def export_board(dest, tip, events, remote, selected=None, check=None):
    from overview import export

    export(dest, board_data(tip, events, remote, selected, check))


def board_data(tip, events, remote, selected=None, check=None):
    board = project(events)
    t = datetime.now(timezone.utc).astimezone()
    from results import current_submissions, dependencies

    current = current_submissions(board, events)

    def card(key, item):
        row = dict(item, blocked=blockers(board, item))
        if item["status"] == "done" and not row["blocked"] and not item.get("question"):
            missing = sorted(set(dependencies(board, key)) - current)
            if missing:
                row["verifyCurrent"] = True
                if not selected:
                    row["verifySources"] = missing
        return row

    data = dict(
        name=ROOT.name,
        decisionCheck=check,
        time=stamp(t),
        tip=tip,
        remote=remote,
        tasks=[card(k, e) for k, e in board.items() if not selected or k == selected],
        history=[e for e in events if not selected or e["id"] == selected],
    )
    if not selected:
        import briefing
        from team import notices

        data["briefing"] = briefing.summarize(
            data["tasks"], t,
            ((n["source"], n["target"], n["to"]) for n in notices(events)),
        )
    return data


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "action",
        nargs="?",
        default="board",
        choices="init board inbox log get new claim progress note handoff take submit withdraw accept return reopen ask resolve".split(),
    )
    p.add_argument("id", nargs="?")
    for k in ("goal", "by", "base", "note", "evidence"):
        p.add_argument("--" + k)
    p.add_argument("--epoch", type=int)
    p.add_argument("--needs", nargs="+")
    p.add_argument("--repo", type=Path, required=PACKAGED)
    p.add_argument("--json", action="store_true")
    p.add_argument("--since")
    p.add_argument("--question")
    p.add_argument("--next-base")
    p.add_argument("--required-base")
    p.add_argument("--json-fields")
    p.add_argument("--html", type=Path)
    p.add_argument("--file", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--checked", action="store_true")
    p.add_argument("--check", type=int, default=15)
    p.add_argument("--ttl", type=int, default=45)
    a = p.parse_args()
    global ROOT
    if a.repo:
        ROOT = a.repo.resolve(strict=True)
        if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
            raise ValueError("请指定工作仓库根目录")
    if a.required_base is not None and a.action != "new":
        raise ValueError("--required-base 仅用于 new")
    if a.json_fields is not None and a.action != "new":
        raise ValueError("--json-fields 仅用于 new")
    if a.next_base and a.action != "reopen":
        raise ValueError("--next-base 仅用于 reopen")
    if a.file and (a.action != "submit" or a.evidence):
        raise ValueError("仅 submit 可用 --file，不能同时传 --evidence")
    if a.out and a.action != "get":
        raise ValueError("--out 仅供 get")
    if a.since is not None and a.action not in ("inbox", "take"):
        raise ValueError("--since 仅供 inbox 或 take")
    if a.action == "init":
        bootstrap()
        return
    if (
        a.action not in ("board", "log", "get", "inbox")
        and git("symbolic-ref", "-q", "HEAD", optional=True) == REF
    ):
        raise ValueError("请先切回开发分支")
    if (a.json and a.action not in ("inbox", "board")) or (
        a.html and (a.action != "board" or a.json)
    ):
        raise ValueError("board 只可选一种输出格式")
    remote, tip, events = read()
    board = project(events)
    t = datetime.now(timezone.utc).astimezone()
    if a.action == "inbox":
        if not a.by or a.id:
            raise ValueError("使用 inbox --by 成员")
        rows = inbox(events, board, a.by, t, checkpoint(tip, events, a.since))
        if a.json:
            print(
                json.dumps(
                    dict(actor=a.by, tip=tip, time=stamp(t), items=rows),
                    ensure_ascii=False,
                )
            )
        else:
            print(stamp(t), tip, a.by, len(rows))
            for row in rows:
                print(
                    row["task"],
                    row["role"],
                    ",".join(row["reasons"]) or "更新",
                    row["goal"],
                )
                for src in row["sources"]:
                    print(
                        "  依赖",
                        src["task"],
                        src["epoch"],
                        src["base"],
                        src["status"],
                        src["note"],
                    )
                for m in row["recent"]:
                    print(" ", m["epoch"], m["author"], m["op"], m["text"])
                for decision in row.get("upstreamDecisions", []):
                    print(
                        "  上游裁决",
                        decision["task"],
                        decision["epoch"],
                        decision["author"],
                        decision["answer"],
                        "… 详见 log"
                        if decision["truncated"] or decision["count"] > 1
                        else "",
                    )
                if row["changes"] > 3:
                    print("  其余记录见 log", row["task"])
        return
    if a.action == "get":
        e = board.get(a.id)
        if (
            not e
            or not a.out
            or e["status"] not in ("review", "done")
            or blockers(board, e)
            or e.get("question")
        ):
            raise ValueError("需提供可复核或已验收的任务及 --out 新文件")
        if a.epoch is not None and e["epoch"] != a.epoch:
            raise ValueError("轮次已变")
        if a.evidence and a.evidence != e["evidence"]:
            raise ValueError("候选已变")
        content = retrieve(tip, e["evidence"])
        with a.out.open("xb") as f:
            f.write(content)
        print(e["status"], e["epoch"], e["evidence"])
        return
    if a.html:
        export_board(a.html, tip, events, remote, a.id)
        print(a.html)
        return
    if a.json and a.action == "board":
        print(
            json.dumps(
                dict(
                    time=stamp(t),
                    tip=tip,
                    remote=remote,
                    tasks=[
                        view(board, e, t)
                        for k, e in board.items()
                        if not a.id or k == a.id
                    ],
                    messages=[
                        {k: m[k] for k in ("id", "epoch", "message", "time", "author")}
                        for m in events
                        if m["action"] == "note" and (not a.id or m["id"] == a.id)
                    ],
                ),
                ensure_ascii=False,
            )
        )
        return
    print(stamp(t), "origin" if remote else "local", tip[:9])
    if a.action == "board":
        print("任务  状态  成员  轮次  目标  输入  进展  复查  到期  证据")
        for k, e in board.items():
            if a.id and k != a.id:
                continue
            print(
                k,
                state(e, t)
                if not blockers(board, e)
                else "依赖受阻 " + ",".join(blockers(board, e)),
                e["owner"] or "-",
                e["epoch"],
                e["goal"],
                e.get("required_base") or e["base"] or "-",
                e["note"],
                e.get("check", "-"),
                e.get("expires", "-"),
                e["evidence"] or "-",
            )
            if e.get("json_fields"):
                print("  JSON 字段", e["json_fields"])
            if e.get("question"):
                print("  待决策", e["question"]["text"])
            if a.id and e.get("brief") != e["note"]:
                print("  原始目标", e["brief"])
            if e.get("decision"):
                print("  已决策", e["decision"]["answer"])
            for m in events:
                if (
                    m["id"] == k
                    and m["action"] == "note"
                    and (a.id or m["epoch"] == e["epoch"])
                ):
                    print(" ", m["author"], m["message"])
    elif a.action == "log":
        for e in events:
            if not a.id or a.id == e["id"]:
                print(json.dumps(e, ensure_ascii=False))
    else:
        content = None
        if a.file:
            if not a.file.is_file() or a.file.is_symlink():
                raise ValueError("需要普通文件")
            with a.file.open("rb") as f:
                content = f.read(LIMIT + 1)
            a.evidence = fingerprint(content)
        print(publish((remote, tip, events), a, content)[0])
        if content is not None:
            print(a.evidence)


if __name__ == "__main__":
    try:
        main()
    except subprocess.TimeoutExpired:
        sys.exit("Git 超时，刷新后核对结果")
    except (ValueError, OSError) as err:
        sys.exit(str(err))
