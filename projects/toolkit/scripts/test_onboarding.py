"""Managed project rule delivery with real, disposable coordination refs."""

import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import bridge
import layout
import onboarding
import portable
import test_bridge


class Rules(unittest.TestCase):
    def setUp(self):
        test_bridge.Client.setUp(self)
        for state in (
            patch.dict(os.environ, self.env, clear=True),
            patch.object(bridge.cg, "ROOT", self.path),
        ):
            state.start()
            self.addCleanup(state.stop)

    git = test_bridge.Client.git
    call = test_bridge.Client.call
    rpc = test_bridge.Client.rpc

    def enroll(self):
        (self.path / "src").mkdir()
        (self.path / "lib").mkdir()
        layout.prepare(self.path, "adopt", ["report=src", "data=lib"], True)
        self.new = {"op": "new", "task": "A", "goal": "report/图表", "note": "check"}
        self.root = self.path / "AGENTS.md"
        self.extra = self.path / "src/AGENTS.md"
        self.extra.write_text("报告规则", encoding="utf8")

    def test_process(self):
        self.enroll()
        new = ("update", self.new)
        tools, rows = self.rpc(
            "X", "work", new, ("rules", {}), new, ("rules", {"module": "report"}), new
        )
        self.assertIn("rules", tools)
        self.assertIsNone(rows[0])
        self.assertIn("src", rows[1]["content"])
        self.assertIsNone(rows[2])
        self.assertEqual(rows[3]["content"], "报告规则")
        self.assertEqual(rows[4]["task"], "A")
        _, rows = self.rpc(
            "X",
            "work",
            (
                "update",
                {"op": "claim", "task": "A", "epoch": 0, "base": "v", "note": "claim"},
            ),
        )
        self.assertIsNone(rows[0])

    def test_order_and_invalidation(self):
        self.enroll()
        before = self.git("rev-parse", "coordination")
        session = bridge.Session(self.path, "X", "work")
        self.root.write_text("a" * (onboarding.PAGE * 2), encoding="utf8")
        page = session.call("rules", {})
        step = page["nextOffset"]
        with self.assertRaises(ValueError):
            session.call("rules", {"offset": step * 2})
        self.root.write_text("b" * (step * 2), encoding="utf8")
        with self.assertRaises(ValueError):
            session.call("rules", {"offset": step})
        session.call("rules", {})
        session.call("rules", {"module": "report"})
        with self.assertRaisesRegex(ValueError, "rules"):
            session.call("update", self.new)
        second = session.call("rules", {"offset": step})
        self.assertEqual(second["nextOffset"], step * 2)
        with self.assertRaisesRegex(ValueError, "rules"):
            session.call("update", self.new)
        last = session.call("rules", {"offset": second["nextOffset"]})
        self.assertIsNone(last["nextOffset"])
        self.assertIn("src", last["content"])
        self.extra.write_text("new", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "module=report"):
            session.call("update", self.new)
        self.assertEqual(before, self.git("rev-parse", "coordination"))
        session.call("rules", {"module": "report"})
        (self.path / "lib/AGENTS.md").write_text("unrelated", encoding="utf8")
        self.assertEqual(session.call("update", self.new)["task"], "A")
        self.root.write_text("new global", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "rules"):
            session.call("update", dict(self.new, task="B"))

    def test_enrolment(self):
        old = bridge.Session(self.path, "X", "work")
        self.enroll()
        with self.assertRaisesRegex(ValueError, "Restart"):
            old.call("update", self.new)
        session = bridge.Session(self.path, "X", "work")
        session.call("rules", {})
        with self.assertRaisesRegex(ValueError, "registered"):
            session.call("update", dict(self.new, goal="other/foo"))
        (self.path / layout.INDEX).rename(self.path / ".cg/previous")
        with self.assertRaisesRegex(ValueError, "Missing"):
            session.call("update", self.new)
        strict = bridge.Session(self.path, "X", "work", require_rules=True)
        with self.assertRaisesRegex(ValueError, "Missing"):
            strict.call("update", self.new)

    def test_review(self):
        self.enroll()
        _, answers = self.rpc(
            "X",
            "work",
            ("rules", {}),
            ("rules", {"module": "report"}),
            ("update", self.new),
            (
                "update",
                {"op": "claim", "task": "A", "epoch": 0, "base": "v", "note": "claim"},
            ),
            (
                "update",
                {
                    "op": "submit",
                    "task": "A",
                    "epoch": 1,
                    "base": "v",
                    "note": "ready",
                    "content": "hello",
                },
            ),
        )
        self.assertEqual(answers[-1]["status"], "review")
        vote = (
            "review",
            {
                "op": "accept",
                "task": "A",
                "epoch": 1,
                "revision": "2cf24dba5fb0",
                "note": "correct",
            },
        )
        _, rows = self.rpc(
            "Y",
            "review",
            ("inspect", {"task": "A", "epoch": 1}),
            vote,
            ("rules", {}),
            vote,
            ("rules", {"module": "report"}),
            vote,
        )
        self.assertIsNone(rows[1])
        self.assertIsNone(rows[3])
        self.assertEqual(rows[5]["status"], "done")

    def test_portable(self):
        self.enroll()
        bundle = self.path.parent / "cg.pyz"
        portable.build(bundle)
        rpc = [
            {"id": i, "jsonrpc": "2.0", "method": method, "params": args}
            for i, (method, args) in enumerate(
                [("initialize", {}), ("tools/call", {"name": "rules", "arguments": {}})]
            )
        ]
        response = subprocess.run(
            [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                bundle,
                "bridge",
                "--repo",
                self.path,
                "--actor",
                "Reader",
            ],
            env=self.env,
            input="".join(json.dumps(item) + "\n" for item in rpc),
            encoding="utf8",
            check=True,
            capture_output=True,
            timeout=30,
        )
        intro, page = [
            json.loads(line)["result"] for line in response.stdout.splitlines()
        ]
        self.assertIn("rules", intro["instructions"])
        self.assertIn("AGENTS.md", page["content"][0]["text"])

    def test_untrusted_path(self):
        self.enroll()
        self.extra.rename(self.path / "unrelated")
        os.link(self.path / "unrelated", self.extra)
        session = bridge.Session(self.path, "X", "work")
        with self.assertRaises(ValueError):
            session.call("rules", {"module": "report"})
