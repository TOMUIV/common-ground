"""Offline tests for the distributed program."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import portable
import test_dependency_release


class Layout(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "项目 ALS"
        self.bundle = self.root.parent / "cg.pyz"
        portable.build(self.bundle)

    def invoke(self, *args, fail=False):
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                self.bundle,
                "layout",
                *args,
                "--repo",
                self.root,
            ],
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            capture_output=True,
            check=False,
            encoding="utf8",
            timeout=20,
        )
        self.assertEqual(proc.returncode != 0, fail, proc.stderr)
        if not fail:
            return json.loads(proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)

    def test_create(self):
        args = ["create", "--module", "分析", "--module", "report"]
        plan = self.invoke(*args)
        self.assertFalse(self.root.exists())
        self.assertEqual(self.invoke(*args, "--apply")["created"], plan["preview"])
        self.assertTrue((self.root / "projects/分析/README.md").exists())
        self.assertFalse(self.invoke(*args, "--apply")["created"])
        self.assertEqual(self.invoke("audit")["audit"], [])
        start = self.invoke("start", "--by", "Liu")
        self.assertTrue(start["managed"])
        self.assertIsNone(start["tip"])
        (self.root / "buffer/table.csv").write_bytes(b"data")
        self.assertIn("待归位 buffer/table.csv", self.invoke("audit")["audit"])
        self.invoke("create", "--module", "other", "--apply", fail=True)

    def test_existing(self):
        (self.root / "src").mkdir(parents=True)
        (self.root / "vendor/.git").mkdir(parents=True)
        for key in ("README.md", "AGENTS.md", "src/main.py"):
            (self.root / key).write_bytes(b"unsaved\r\n")
        args = ["adopt", "--module", "app=src"]
        preview = self.invoke(*args)
        self.assertEqual(preview["preview"], [".cg/project.json"])
        self.assertNotIn("缺少入口 .cg/project.json", preview["audit"])
        self.assertIn("缺少入口 src/README.md", preview["audit"])
        self.assertFalse((self.root / ".cg").exists())
        self.invoke("create", "--apply", fail=True)
        self.invoke("adopt", "--module", "lib=vendor", "--apply", fail=True)
        self.assertFalse((self.root / ".cg").exists())
        result = self.invoke(*args, "--apply")
        self.assertIn("需人工核对 vendor", result["audit"])
        self.assertIn("缺少入口 src/README.md", result["audit"])
        for key in ("README.md", "AGENTS.md", "src/main.py"):
            self.assertEqual((self.root / key).read_bytes(), b"unsaved\r\n")
        self.assertEqual(self.invoke(*args, "--apply")["created"], [])

    def test_bad_paths(self):
        self.root.mkdir()
        for name in ("../escape", "NUL", "report/test", "a=b", ".git", "A:"):
            self.invoke("create", "--apply", "--module", name, fail=True)
        self.invoke(
            "create", "--module", "App", "--module", "app", "--apply", fail=True
        )
        self.invoke("adopt", "--module", "a=../outside", "--apply", fail=True)
        self.assertFalse(list(self.root.iterdir()))

    def test_redirect(self):
        self.root.mkdir()
        target = self.root.parent / "outside"
        target.mkdir()
        try:
            (self.root / ".cg").symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("symlink privilege")
        self.invoke("adopt", "--apply", fail=True)
        self.assertFalse(list(target.iterdir()))


class Handoff(unittest.TestCase):
    fixture = test_dependency_release.Release
    setUp = fixture.setUp
    call = fixture.call
    git = fixture.git
    new = fixture.new
    act = fixture.act
    finish = fixture.finish

    def test_start(self):
        self.new("Data")
        self.act("claim", "Data", 0)
        before = self.git("rev-parse", "coordination")
        start = json.loads(self.call("layout", "start", "--by", "Dev"))
        self.assertEqual(start["tip"], before)
        self.assertEqual(start["unmapped"], ["Data"])
        self.assertEqual(start["inbox"][0]["task"], "Data")
        self.assertEqual(start["inbox"][0]["reasons"], ["active"])
        self.assertEqual(
            json.loads(self.call("layout", "start", "--by", "Other"))["inbox"], []
        )
        self.assertEqual(self.git("rev-parse", "coordination"), before)
        self.act("submit", "Data", 1)
        self.act("accept", "Data", 1, "Reviewer")
        closed = json.loads(self.call("layout", "start", "--by", "Dev"))
        self.assertEqual(closed["groups"]["Data"]["acceptedCount"], 1)
        self.assertEqual(closed["groups"]["Data"]["byState"], {})
        self.assertEqual(closed["otherHistoryCount"], 1)

    def test_release(self):
        for key, parent in [
            ("Data", None),
            ("Analysis", "Data"),
            ("Report", "Analysis"),
            ("Terms", None),
        ]:
            self.new(key, parent)
            self.finish(key)
        before = self.git("rev-parse", "coordination")
        self.assertEqual(
            json.loads(self.call("layout", "brief"))["counts"], {"已验收": 4}
        )
        self.assertEqual(before, self.git("rev-parse", "coordination"))
        self.act("reopen", "Data", 1, "Reviewer")
        self.finish("Data", 1)
        result = json.loads(self.call("layout", "brief", "--impact", "Data"))
        self.assertEqual(result["counts"], {"已验收": 1, "依赖受阻": 2})
        self.assertNotIn("Terms", result["groups"])
        self.assertEqual(result["groups"]["Report"]["tasks"][0]["blocked"], ["Data"])
        self.assertEqual(result["tip"], self.git("rev-parse", "coordination"))
        short = json.loads(self.call("layout", "brief", "--summary"))
        self.assertEqual(short["groups"]["Terms"]["byState"], {"已验收": ["Terms"]})
        self.assertEqual(short["groups"]["Report"]["byState"], {"依赖受阻": ["Report"]})
        self.assertNotIn("evidence", json.dumps(short))
        self.assertTrue(short["offline"])
