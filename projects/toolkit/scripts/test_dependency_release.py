"""Exercise revision changes through the portable CLI in a disposable repository."""

import json
import subprocess
import sys
import unittest
from datetime import datetime, timezone

import portable
import test_cg


class Release(unittest.TestCase):
    # Borrow the isolated Git fixture, not the source CLI.
    setUp = test_cg.Cli.setUp
    git = test_cg.Cli.git
    new = test_cg.Cli.new
    act = test_cg.Cli.act
    finish = test_cg.Cli.finish
    board = test_cg.Cli.board

    def call(self, *args, fail=False):
        package = self.path.parent / "cg.pyz"
        if not package.exists():
            portable.build(package)
        tip = self.git("rev-parse", "coordination") if fail else None
        process = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", package, *args, "--repo", self.path],
            cwd=self.path.parent,
            env=self.env,
            check=False,
            capture_output=True,
            encoding="utf8",
            timeout=45,
        )
        if fail:
            self.assertNotEqual(process.returncode, 0)
            self.assertIn("依赖未验收或版本失效", process.stderr + process.stdout)
            self.assertEqual(self.git("rev-parse", "coordination"), tip)
        else:
            self.assertEqual(process.returncode, 0, (args, process.stderr))
        return process.stdout

    def test_chain(self):
        self.new("A")
        self.finish("A")
        self.new("B", "A")
        self.finish("B")
        for key in ("Open", "Active", "Review", "Done"):
            self.new(key, "B")
        self.act("claim", "Active", 0)
        self.act("claim", "Review", 0)
        self.act("submit", "Review", 1)
        self.finish("Done")
        self.assertTrue(self.board()["Done"]["usable"])
        self.act("reopen", "A", 1, "Reviewer")
        self.assertFalse(self.board()["Done"]["usable"])
        self.finish("A", 1)
        board = self.board()
        self.assertEqual(board["B"]["pins"], {"A": 1})
        self.assertEqual(board["A"]["epoch"], 2)
        for key in ("B", "Open", "Active", "Review", "Done"):
            self.assertEqual(board[key]["blocked"], ["A"])
            self.assertFalse(board[key]["usable"])
        self.act("claim", "Open", 0, fail=True)
        self.act("submit", "Active", 1, fail=True)
        self.act("accept", "Review", 1, "Reviewer", True)
        self.act("reopen", "B", 1, "Reviewer")
        self.finish("B", 1)
        board = self.board()
        self.assertEqual(board["B"]["pins"], {"A": 2})
        self.assertEqual(board["Open"]["blocked"], [])
        self.new("Fresh", "B")
        self.finish("Fresh")
        fresh = self.board()["Fresh"]
        self.assertTrue(fresh["usable"])
        self.assertEqual(fresh["pins"], {"B": 2})
        for key in ("Active", "Review", "Done"):
            self.assertEqual(board[key]["blocked"], ["B"])
        self.act("accept", "Review", 1, "Reviewer", True)
        self.act("handoff", "Active", 1)
        self.act("return", "Review", 1, "Reviewer")
        self.act("reopen", "Done", 1, "Reviewer")
        for key in ("Open", "Active", "Review", "Done"):
            self.finish(key, int(key != "Open"))
        board = self.board()
        for key in ("Open", "Active", "Review", "Done"):
            self.assertTrue(board[key]["usable"])
            self.assertEqual(board[key]["pins"], {"B": 2})
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_legacy(self):
        # Pre-dependency "new" events omitted needs and pins.
        row = {
            "id": "Legacy",
            "status": "open",
            "goal": "legacy",
            "owner": "",
            "epoch": 0,
            "base": "",
            "evidence": "",
            "author": "Lead",
            "action": "new",
            "note": "legacy",
            "time": datetime.now(timezone.utc).isoformat(),
        }
        self.git("commit", "--allow-empty", "-m", "project")
        self.git("switch", "coordination")
        (self.path / "events.jsonl").write_text(json.dumps(row) + "\n", encoding="utf8")
        self.git("commit", "-am", "legacy")
        self.git("switch", "main")
        self.finish("Legacy")
        self.new("Child", "Legacy")
        self.finish("Child")
        self.assertEqual(self.board()["Child"]["pins"], {"Legacy": 1})
