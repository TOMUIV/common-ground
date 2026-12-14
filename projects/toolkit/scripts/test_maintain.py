import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import layout
import maintain
import portable


class Maintain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name).resolve() / "试 验"
        self.r.mkdir()
        (self.r / "projects").mkdir()
        layout.prepare(self.r, "adopt", [], True)
        self.index = self.r / maintain.MAP
        self.manifest = self.r / layout.INDEX

    def test_discovery(self):
        self.index.write_bytes(b"# handwritten\r\n")
        for mod in ("analysis", "scratch", "vendor", "repo", "incomplete"):
            p = self.r / "projects" / mod
            p.mkdir()
            if mod != "incomplete":
                (p / "README.md").write_text("notes")
        (self.r / "projects/repo/.git").mkdir()
        report = maintain.reconcile(self.r)
        self.assertEqual(report["added"], ["analysis"])
        self.assertEqual(len(report["review"]), 4)
        self.assertEqual(layout.manifest(self.r), {})
        maintain.reconcile(self.r, apply=report["token"])
        self.assertTrue(self.index.read_bytes().startswith(b"# handwritten\r\n"))
        self.assertEqual(layout.manifest(self.r), {"analysis": "projects/analysis"})
        self.assertEqual(maintain.reconcile(self.r)["changes"], [])

    def test_interference(self):
        token = maintain.reconcile(self.r)["token"]
        self.index.write_bytes(b"other")
        with self.assertRaises(ValueError):
            maintain.reconcile(self.r, apply=token)
        self.assertEqual(self.index.read_bytes(), b"other")
        lock = self.r / ".cg/maintain.lock"
        lock.touch()
        with self.assertRaises(FileExistsError):
            maintain.reconcile(self.r, apply=token)
        self.assertTrue(lock.exists())

    def test_protect(self):
        args = (self.r, "report", "Final report")
        maintain.reconcile(*args, apply=maintain.reconcile(*args)["token"])
        with self.assertRaises(ValueError):
            maintain.reconcile(*args)
        self.index.write_bytes(
            self.index.read_bytes().replace(b"[report]", b"[edited]")
        )
        with self.assertRaises(ValueError):
            maintain.reconcile(self.r)
        self.assertIn(b"[edited]", self.index.read_bytes())

    def test_blank_and_extensionless(self):
        d = self.r / "projects/inputs"
        d.mkdir()
        md = d / "README.md"
        plain = d / "README"
        md.write_bytes(b" \r\n")
        plain.write_bytes(b"keep")
        self.assertEqual(maintain.reconcile(self.r)["added"], ["inputs"])
        args = (self.r, "inputs", "data")
        with self.assertRaises(ValueError):
            maintain.reconcile(*args)
        self.assertEqual(plain.read_bytes(), b"keep")
        plain.write_bytes(b"")
        maintain.reconcile(*args, apply=maintain.reconcile(*args)["token"])
        self.assertIn(b"data", md.read_bytes())
        md.unlink()
        maintain.reconcile(*args, apply=maintain.reconcile(*args)["token"])
        self.assertIn(b"data", plain.read_bytes())
        self.assertFalse(md.exists())

    def test_nested(self):
        (self.r / "projects/nested").mkdir()
        (self.r / "projects/nested/.git").touch()
        with self.assertRaises(ValueError):
            maintain.reconcile(self.r, "nested", "hello")
        with self.assertRaises(ValueError):
            maintain.reconcile(self.r, "bad=../other", "hello")
        os.link(self.manifest, self.r / "alias")
        with self.assertRaises(ValueError):
            maintain.reconcile(self.r)

    def test_packaged(self):
        exe = self.r.parent / "cg.pyz"
        portable.build(exe)
        cmd = [
            sys.executable,
            "-I",
            "-X",
            "utf8",
            exe,
            "maintain",
            "--repo",
            self.r,
            "--module",
            "数据",
            "--purpose",
            "核对输入版本",
        ]
        token = json.loads(subprocess.check_output(cmd, timeout=20))["token"]
        with subprocess.Popen(
            [*cmd, "--apply", token], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as a:
            b = subprocess.run(
                [*cmd, "--apply", token], capture_output=True, timeout=20, check=False
            )
            a.communicate(timeout=20)
        self.assertEqual(sorted([a.returncode, b.returncode]), [0, 2])
        self.assertEqual(layout.manifest(self.r), {"数据": "projects/数据"})
        self.assertEqual(maintain.reconcile(self.r)["changes"], [])
        self.assertTrue((self.r / "projects/数据/README.md").is_file())

    def test_create_policy(self):
        fresh = self.r.parent / "managed"
        (fresh / ".git").mkdir(parents=True)
        layout.prepare(fresh, "create", ["data", "analysis"], True)
        self.assertEqual(maintain.reconcile(fresh)["changes"], [])
        (fresh / "projects/data/README.md").write_text("  ")
        maintain.require_handoff(fresh, "analysis/results")
        for goal in ("data/table", "unknown/table", "analysis"):
            with self.assertRaises(ValueError):
                maintain.require_handoff(fresh, goal)
        self.assertTrue(
            layout.start(fresh, "Agent", "local", None)["maintenance"]["review"]
        )

    def test_scoped_legacy(self):
        maintain.require_handoff(self.r, "legacy")
        for name in ["one", "two"]:
            (self.r / "projects" / name).mkdir()
            (self.r / "projects" / name / "README").write_text(name)
        args = {"root": self.r, "spec": "one", "enable": True}
        maintain.reconcile(**args, apply=maintain.reconcile(**args)["token"])
        self.assertEqual(list(layout.manifest(self.r)), ["one"])
        (self.r / "projects/one/README.md").write_text(" ")
        maintain.require_handoff(self.r, "one/summary")
        with self.assertRaises(ValueError):
            maintain.require_handoff(self.r, "two/summary")
        self.index.write_text("deleted")
        with self.assertRaises(ValueError):
            maintain.require_handoff(self.r, "one/summary")
