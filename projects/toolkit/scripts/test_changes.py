"""Status hints must describe the actual write, including a retried append."""

import json
import unittest
from unittest.mock import patch

import bridge
import cg
import test_runtime


class Changes(unittest.TestCase):
    setUp = test_runtime.Runtime.setUp
    call = test_runtime.Runtime.call
    git = test_runtime.Runtime.git
    new = test_runtime.Runtime.new

    def test_race(self):
        self.new("B")
        self.new("Private")
        user = bridge.Session(self.path, "Lin", "work")
        user.call("board", {"task": "A"})
        self.call(
            "claim",
            "Private",
            "--by",
            "Dev",
            "--base",
            "v1",
            "--epoch",
            "0",
            "--note",
            "private",
        )
        save = cg.save
        writes = []

        def race(*args):
            writes.append(args[1])
            if len(writes) == 1:
                self.call(
                    "claim",
                    "A",
                    "--by",
                    "Dev",
                    "--base",
                    "v1",
                    "--epoch",
                    "0",
                    "--note",
                    "private",
                )
            return save(*args)

        with patch.object(cg, "save", race):
            receipt = user.call(
                "update", dict(op="claim", task="B", epoch=0, base="v1", note="start")
            )
        self.assertEqual(len(writes), 2)
        self.assertEqual(receipt["commit"], cg.read()[1])
        self.assertEqual([r["task"] for r in receipt["changedSinceBoard"]], ["A"])
        self.assertTrue(receipt["changedSinceBoard"][0]["assigned"])
        self.assertNotIn("private", json.dumps(receipt).lower())
        note = dict(op="note", task="B", epoch=1, note="ok")
        self.assertIn("changedSinceBoard", user.call("update", note))
        user.call("board", {"task": "A"})
        self.assertNotIn("changedSinceBoard", user.call("update", note))

    def test_damaged_clock(self):
        user = bridge.Session(self.path, "Lin", "work")
        user.call("board", {"task": "A"})
        self.new("B")
        _, tip, events = cg.read()
        events.append(
            events[0] | {"status": "active", "expires": "invalid", "action": "claim"}
        )
        cg.save(False, tip, events)
        result = user.call("update", dict(op="note", task="B", epoch=0, note="test"))
        self.assertEqual(result["commit"], cg.read()[1])
        self.assertEqual(
            result["changedSinceBoard"], [{"task": "A", "status": "unknown"}]
        )

    def test_bounds(self):
        user = bridge.Session(self.path, "Lin", "work")
        seen = user.call("board", {})["tasks"][0]
        _, tip, events = cg.read()
        for i in range(10):
            k = f"X{i}"
            events.append(events[0] | {"id": k, "goal": k})
            user.observed[k] = bridge.brief(seen) | {"task": k, "status": "active"}
        cg.save(False, tip, events)
        row = user.call("update", dict(op="note", task="A", epoch=0, note="test"))
        self.assertEqual(len(row["changedSinceBoard"]), 8)
        self.assertTrue(row["moreChanges"])
        self.assertNotIn("A", [r["task"] for r in row["changedSinceBoard"]])
