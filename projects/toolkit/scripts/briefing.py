"""Rebuild responsibility, module and project views without a resident process."""

from collections import Counter, defaultdict
from datetime import datetime
from unicodedata import normalize


def responsibility(task, now):
    if task["status"] != "active" or not task.get("owner"):
        return None
    try:
        if datetime.fromisoformat(task["expires"]) <= now:
            return "expired"
        if datetime.fromisoformat(task["check"]) <= now:
            return "check"
    except (KeyError, TypeError, ValueError):
        return "check"
    if task.get("question") or task["blocked"]:
        return "waiting"
    return "working"


def summarize(tasks, now, updates=()):
    """Count signed names, never processes. One name can have several obligations."""
    people = defaultdict(list)
    groups = {}
    overlap = defaultdict(list)
    decisions, risks, ready, review = [], [], [], []
    states = ("expired", "check", "waiting", "working")
    for t in tasks:
        key = t["id"]
        module, _, target = t["goal"].partition("/")
        group = groups.setdefault(module, dict(counts=Counter(), tasks=[], incoming=[]))
        state = responsibility(t, now)
        if state:
            people[t["owner"]].append(dict(task=key, module=module, state=state))
        if t.get("question"):
            decisions.append(key)
            label = "decision"
        elif t["blocked"]:
            label = "blocked"
        elif t.get("verifyCurrent"):
            label = "verify"
        else:
            label = state or t["status"]
        if label == "review":
            review.append(key)
        if label == "done":
            ready.append(key)
        if label in ("blocked", "verify") or state in ("check", "expired"):
            risks.append(key)
        group["counts"][label] += 1
        group["tasks"].append(key)
        base = t.get("required_base") or t.get("base")
        if target and base and t["status"] != "done":
            name = " ".join(normalize("NFKC", target).casefold().split())
            if name:
                overlap[name, base].append(key)
    for source, target, module in updates:
        if module in groups:
            groups[module]["incoming"].append([source, target])
    roster = []
    counts = dict.fromkeys(states, 0)
    for owner, duties in sorted(people.items()):
        primary = min((d["state"] for d in duties), key=states.index)
        counts[primary] += 1
        holding = any(d["state"] != "expired" for d in duties)
        roster.append(dict(owner=owner, state=primary, holding=holding, duties=duties))
    return dict(
        counts=counts,
        holding=sum(r["holding"] for r in roster),
        members=roster,
        groups=groups,
        decisions=decisions,
        risks=risks,
        ready=ready,
        review=review,
        overlaps=[keys for keys in overlap.values() if len(keys) > 1],
    )


def page(data, module=None, offset=0):
    view = data["briefing"]
    if module is None:
        rows = [
            dict(module=name, counts=g["counts"], incoming=len(g["incoming"]))
            for name, g in sorted(view["groups"].items())
        ]
    else:
        if module not in view["groups"]:
            raise ValueError("No tasks for that module")
        g = view["groups"][module]
        rows = [
            dict(
                task=t["id"],
                goal=t["goal"],
                status=t["status"],
                owner=t.get("owner") if t["status"] == "active" else None,
                held=bool(t["blocked"] or t.get("question") or t.get("verifyCurrent")),
            )
            for t in data["tasks"]
            if t["goal"].partition("/")[0] == module
        ]
        rows.extend(dict(source=s, target=t) for s, t in g["incoming"])
        rows.extend(
            dict(overlap=keys[:20], total=len(keys))
            for keys in view["overlaps"]
            if set(keys).intersection(g["tasks"])
        )
    end = offset + 20
    return dict(
        tip=data["tip"],
        time=data["time"],
        scope=module,
        members=view["counts"],
        holding=view["holding"],
        totals={
            key: len(view[key])
            for key in ("decisions", "risks", "review", "ready", "overlaps")
        },
        items=rows[offset:end],
        nextOffset=end if end < len(rows) else None,
    )
