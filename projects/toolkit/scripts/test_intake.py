"""Exercise staging with only synthetic materials."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import intake
import layout
import portable


class Intake(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        isolate = patch.dict(
            os.environ,
            {k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            clear=True,
            GIT_ALLOW_PROTOCOL="file",
            GIT_CONFIG_COUNT="0",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=str(Path(temp.name) / "empty"),
        )
        isolate.start()
        self.addCleanup(isolate.stop)
        self.root = Path(temp.name) / "ALS"
        self.root.mkdir()
        layout.prepare(self.root, "create", ["分析", "report"], True)
        self.src = self.root / "buffer/分析-统计.csv"
        self.src.write_bytes(b"x\n42\n")
        self.target = self.root / "projects/分析/data" / self.src.name
        self.args = (self.root, self.src.name, "分析", "input")

    def test_portable(self):
        bundle = self.root.parent / "bundle.pyz"
        portable.build(bundle)

        def run(*args):
            return json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-I",
                        "-X",
                        "utf8",
                        bundle,
                        "intake",
                        "--repo",
                        self.root,
                        self.src.name,
                        *args,
                    ],
                    timeout=20,
                )
            )

        hints = run()
        self.assertEqual(hints["suggestModules"], ["分析"])
        self.assertEqual(hints["suggestRole"], "input")
        self.assertNotIn("token", hints)
        opts = ["--module", "分析", "--role", "input"]
        token = run(*opts)["token"]
        self.assertFalse(self.target.exists())
        self.assertEqual(run(*opts, "--apply", token)["status"], "copied")
        self.assertEqual(self.src.read_bytes(), self.target.read_bytes())
        self.assertEqual(run(*opts)["status"], "duplicate")

    def test_change(self):
        token = intake.plan(*self.args)["token"]
        with self.assertRaises(ValueError):
            intake.copy(*self.args[:3], "candidate", token)
        self.src.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            intake.copy(*self.args, token)
        self.assertFalse(self.target.exists())

    def test_existing(self):
        self.target.parent.mkdir()
        other = self.target.parent / "previous.csv"
        other.write_bytes(self.src.read_bytes())
        self.assertEqual(
            intake.plan(*self.args)["existing"], "projects/分析/data/previous.csv"
        )
        self.target.write_bytes(b"manual")
        self.assertEqual(intake.plan(*self.args)["status"], "conflict")
        self.assertEqual(self.target.read_bytes(), b"manual")

    def test_paths(self):
        for name in (
            "../private",
            "a/b",
            "a\\b",
            "AGENTS.md",
            ".gitignore",
            "README.md",
            "NUL",
        ):
            with self.assertRaises(ValueError):
                intake.plan(self.root, name, "分析", "input")
        plan = intake.plan(self.root, self.src.name, role="shared")
        self.assertTrue(plan["target"].startswith("shared/references/"))
        self.assertEqual(
            intake.plan(*self.args[:3], "candidate")["target"],
            "projects/分析/output/" + self.src.name,
        )

    def test_copy_failure(self):
        token = intake.plan(*self.args)["token"]
        with (
            patch("intake.shutil.copyfileobj", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            intake.copy(*self.args, token)
        self.assertFalse(list(self.target.parent.iterdir()))
        self.assertTrue(self.src.exists())

    def test_race(self):
        token = intake.plan(*self.args)["token"]

        def competing_write(src, dst, length):
            dst.write(src.read())
            self.target.write_bytes(b"manual")

        with (
            patch("intake.shutil.copyfileobj", side_effect=competing_write),
            self.assertRaises(FileExistsError),
        ):
            intake.copy(*self.args, token)
        self.assertEqual(self.target.read_bytes(), b"manual")
