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

    def test_delegation(self):
        def start(mode="work", module="summary"):
            return bridge.Session(self.path, "X", mode, maintain_module=module)

        with self.assertRaises(ValueError):
            start()
        self.enroll()
        self.assertNotIn("maintain", bridge.Session(self.path, "X", "work").tools)
        for mode in ("review", "read"):
            with self.assertRaises(ValueError):
                start(mode)
        with self.assertRaises(ValueError):
            start(module="summary=src")
        s = start()
        args = {"purpose": "核算汇总"}
        with self.assertRaises(ValueError):
            s.call("maintain", args)
        s.call("rules", {})
        with self.assertRaises(ValueError):
            s.call("maintain", dict(args, module="other"))
        preview = s.call("maintain", args)
        self.assertEqual(preview["added"], ["summary"])
        apply = dict(args, token=preview["token"])
        other = start()
        other.call("rules", {})
        with self.assertRaises(ValueError):
            other.call("maintain", apply)
        with self.assertRaises(ValueError):
            s.call("maintain", dict(apply, purpose="changed"))
        self.assertTrue(s.call("maintain", apply)["applied"])
        with self.assertRaises(ValueError):
            s.call("maintain", {})
        self.assertIn("projects/summary", s.call("rules", {})["content"])
        self.assertFalse(s.call("maintain", {})["changes"])
        with self.assertRaises(ValueError):
            s.call("maintain", args)

    def test_delegation_rules(self):
        self.enroll()
        s = bridge.Session(self.path, "X", "work", maintain_module="report")
        s.call("rules", {})
        with self.assertRaises(ValueError):
            s.call("maintain", {"purpose": "first"})
        s.call("rules", {"module": "report"})
        token = s.call("maintain", {"purpose": "first"})["token"]
        file = self.path / "src/README.md"
        file.write_bytes(b"original")
        with self.assertRaises(ValueError):
            s.call("maintain", {"purpose": "first", "token": token})
        self.assertEqual(file.read_bytes(), b"original")
        path = self.path / "projects/demo"
        path.mkdir(parents=True)
        (path / "AGENTS.md").write_bytes(b"check first")
        s = bridge.Session(self.path, "X", "work", maintain_module="demo")
        s.call("rules", {})
        before = (self.path / ".cg/project.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "Unknown project module"):
            s.call("rules", {"module": "demo"})
        with self.assertRaisesRegex(ValueError, "Local rules found"):
            s.call("maintain", {"purpose": "second"})
        self.assertEqual((self.path / ".cg/project.json").read_bytes(), before)
        self.assertEqual((path / "AGENTS.md").read_bytes(), b"check first")
        self.assertFalse((path / "README.md").exists())
        self.assertFalse((path.parent / "_index.md").exists())

    def test_guide(self):
        self.enroll()
        guide = self.path / "src/README"
        guide.write_bytes(b"a" * onboarding.PAGE + b"end")
        self.assertNotIn("guide", bridge.Session(self.path, "X").tools)
        with self.assertRaises(ValueError):
            bridge.Session(self.path, "X", guide_module="unknown")
        s = bridge.Session(self.path, "X", "work", guide_module="report")
        with self.assertRaises(ValueError):
            s.call("guide", {})
        s.call("rules", {})
        s.call("rules", {"module": "report"})
        with self.assertRaisesRegex(ValueError, "Read guide"):
            s.call("update", self.new)
        with self.assertRaises(ValueError):
            s.call("guide", {"module": "data"})
        with self.assertRaises(ValueError):
            s.call("guide", {"offset": onboarding.PAGE})
        page = s.call("guide", {})
        with self.assertRaisesRegex(ValueError, "Read guide"):
            s.call("update", self.new)
        self.assertEqual(
            s.call("guide", {"offset": page["nextOffset"]})["content"], "end"
        )
        self.assertEqual(s.call("update", self.new)["task"], "A")
        bridge.handle(s, "initialize", {})
        s.call("rules", {})
        s.call("rules", {"module": "report"})
        with self.assertRaisesRegex(ValueError, "Read guide"):
            s.guide.require("report/item")
        guide.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "changed"):
            s.call("guide", {})
        with self.assertRaisesRegex(ValueError, "changed"):
            s.guide.require("report/item")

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
        tools, data = self.rpc(
            "X", "read", ("briefing", {}), ("briefing", {"module": "report"})
        )
        self.assertIn("briefing", tools)
        self.assertEqual(data[0]["items"][0]["module"], "report")
        self.assertEqual(data[1]["items"][0]["task"], "A")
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

    def test_managed_handoff(self):
        import maintain

        self.enroll()
        path = self.path / "src/README.md"
        path.write_text("report")
        preview = maintain.reconcile(self.path, enable=True)
        maintain.reconcile(self.path, enable=True, apply=preview["token"])
        u = bridge.Session(self.path, "X", "work")
        u.call("rules", {})
        u.call("rules", {"module": "report"})
        u.call("update", self.new)
        u.call(
            "update",
            {"op": "claim", "task": "A", "epoch": 0, "base": "v", "note": "claim"},
        )
        submit = {
            "op": "submit",
            "task": "A",
            "epoch": 1,
            "base": "v",
            "content": "hello",
            "note": "ready",
        }
        before = self.git("rev-parse", "coordination")
        path.write_text("")
        with self.assertRaisesRegex(ValueError, "maintain"):
            u.call("update", submit)
        self.assertEqual(before, self.git("rev-parse", "coordination"))
        self.call(
            "submit",
            "A",
            "--by",
            "X",
            "--epoch",
            "1",
            "--base",
            "v",
            "--evidence",
            "r1",
            "--note",
            "check",
            fail=True,
            error="maintain",
        )
        path.write_text("verified")
        self.assertEqual(u.call("update", submit)["status"], "review")
        path.write_text("")
        self.call(
            "accept",
            "A",
            "--by",
            "Y",
            "--epoch",
            "1",
            "--base",
            "v",
            "--evidence",
            bridge.cg.fingerprint(b"hello"),
            "--checked",
            "--note",
            "check",
            fail=True,
            error="maintain",
        )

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
