"""Controlled two-parent histories, without modifying any real branch."""

from datetime import datetime, timezone
import json
from types import SimpleNamespace
import unittest

import cg
import guard
import test_decide


class ReceiptRange(unittest.TestCase):
    setUp = test_decide.Decisions.setUp
    git = test_decide.Decisions.git
    call = test_decide.Decisions.call
    dump = test_decide.Decisions.dump

    def event(self, action="accept", task="DOC"):
        return cg.change(
            cg.project(cg.load_events(self.tip)),
            SimpleNamespace(
                id=task,
                action=action,
                epoch=1,
                by="Peer",
                base="v2",
                evidence="demo-" + task,
                checked=True,
                note="checked",
            ),
            datetime.now(timezone.utc),
        )

    def commit(self, base, events, *sides, extra=False):
        body = "".join(json.dumps(row) + "\n" for row in cg.load_events(base) + events)
        blob = cg.git("hash-object", "-w", "--stdin", data=body.encode())
        tree = f"100644 blob {blob}\tevents.jsonl\n"
        if extra:
            tree += f"100644 blob {blob}\tother\n"
        oid = cg.git("mktree", data=tree.encode())
        return self.git(
            "commit-tree",
            oid,
            "-p",
            base,
            *[s for parent in sides for s in ("-p", parent)],
            "-m",
            "fixture" + str(len(sides)),
        )

    def validate(self, end, base=None):
        return guard.check_range(base or self.tip, end, b"{}", allow_receipts=True)

    def test_fresh_then_outside(self):
        event = self.event()
        side = self.commit(self.tip, [event])
        first = self.commit(self.tip, [self.event("note", "DATA")])
        end = self.commit(first, [event], side)
        self.assertEqual(self.validate(end)["receipts"], 1)
        with self.assertRaisesRegex(ValueError, "单父"):
            guard.check_range(self.tip, end, b"{}")
        with self.assertRaisesRegex(ValueError, "第一父链"):
            self.validate(end, first)

    def test_changed_inputs(self):
        event = self.event("return", "API")
        side = self.commit(self.tip, [event])
        for key in ("DATA", "API"):
            first = self.commit(self.tip, [self.event("note", key)])
            with self.assertRaisesRegex(ValueError, "任务已变化"):
                self.validate(self.commit(first, [event], side))

    def test_contents(self):
        e = self.event()
        side = self.commit(self.tip, [e])
        for changed in (
            dict(e, author="Lin"),
            dict(e, decision={"answer": "bad"}),
            dict(e, action="resolve"),
            dict(e, evidence="other"),
        ):
            altered = self.commit(self.tip, [changed])
            with self.assertRaises(ValueError):
                self.validate(self.commit(self.tip, [changed], altered))
        for bad in (
            self.commit(self.tip, [dict(e, note="different")]),
            self.commit(self.tip, [e, e]),
            self.commit(self.tip, [e], extra=True),
        ):
            with self.assertRaises(ValueError):
                self.validate(self.commit(self.tip, [e], bad))
        with self.assertRaisesRegex(ValueError, "额外文件"):
            self.validate(self.commit(self.tip, [e], side, extra=True))
        with self.assertRaisesRegex(ValueError, "一条复核"):
            self.validate(self.commit(self.tip, [e, e], side))


if __name__ == "__main__":
    unittest.main()
