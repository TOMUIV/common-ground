"""Offline integration tests. Each test gets a disposable repository."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cg


class Cli(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "空 格"
        self.path.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            GIT_ALLOW_PROTOCOL="file",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=str(self.path / "empty"),
            PYTHONUTF8="1",
            GIT_CONFIG_COUNT="0",
            GIT_AUTHOR_NAME="test",
            GIT_COMMITTER_NAME="test",
            GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_EMAIL="test@example.invalid",
        )
        self.git("init", "-q", "-b", "main")
        self.call("init")

    def git(self, *args):
        return (
            subprocess.check_output(
                ["git", "-C", self.path, *args], env=self.env, timeout=20
            )
            .decode()
            .strip()
        )

    def call(self, *args, fail=False, error=None):
        r = subprocess.run(
            [sys.executable, cg.__file__, "--repo", self.path, *args],
            env=self.env,
            capture_output=True,
            encoding="utf8",
            timeout=40,
        )
        self.assertEqual(r.returncode != 0, fail, (args, r.stdout, r.stderr))
        if error is not None:
            self.assertIn(error, r.stderr)
        return r.stdout

    def board(self):
        return {t["id"]: t for t in json.loads(self.call("board", "--json"))["tasks"]}

    def test_decision(self):
        self.new("Up")
        self.finish("Up")
        self.new("Child", "Up")
        self.act("claim", "Child", 0)
        self.call("ask", "Up", "--epoch", "1", "--by", "Dev", "--note", "选哪个版本")
        self.assertEqual(self.board()["Child"]["blocked"], ["Up"])
        self.assertIn("Child 依赖受阻 Up", self.call("board", "Child"))
        self.assertFalse(self.board()["Up"]["usable"])
        self.assertTrue(self.board()["Child"]["assigned"])
        self.act("submit", "Child", 1, fail=True)
        args = [
            "resolve",
            "Up",
            "--by",
            "Owner",
            "--epoch",
            "1",
            "--note",
            "保留 v1",
            "--checked",
            "--question",
        ]
        self.call(*args, "另一个问题", fail=True)
        self.call(*args, "选哪个版本")
        self.assertEqual(self.board()["Up"]["decision"]["answer"], "保留 v1")
        self.assertTrue(self.board()["Up"]["usable"])
        self.act("submit", "Child", 1)
        self.assertEqual(self.board()["Child"]["blocked"], [])

    def new(self, k, needs=None, fail=False):
        self.call(
            "new",
            k,
            "--goal",
            k,
            "--by",
            "开发",
            "--note",
            "目标",
            *(["--needs", needs] if needs else []),
            fail=fail,
        )

    def act(self, op, k, n, by="Dev", fail=False):
        self.call(
            op,
            k,
            "--epoch",
            str(n),
            "--by",
            by,
            "--base",
            "v1",
            "--evidence",
            "r1",
            "--checked",
            "--note",
            "确认",
            fail=fail,
        )

    def finish(self, k, n=0):
        self.act("claim", k, n)
        self.act("submit", k, n + 1)
        self.act("accept", k, n + 1, "Reviewer")

    def test_dependencies(self):
        self.new("A")
        self.new("B", "A")
        self.new("C", "B")
        self.act("claim", "B", 0, fail=True)
        self.finish("A")
        self.finish("B")
        self.act("claim", "C", 0)
        self.act("reopen", "A", 1, "Reviewer")
        self.assertEqual(self.board()["C"]["blocked"], ["A"])
        self.finish("A", 1)
        self.assertEqual(self.board()["C"]["blocked"], ["A"])
        self.act("submit", "C", 1, fail=True)
        self.act("reopen", "B", 1, "Reviewer")
        self.finish("B", 1)
        self.assertEqual(self.board()["C"]["blocked"], ["B"])
        self.act("handoff", "C", 1)
        self.assertFalse(self.board()["C"]["assigned"])
        self.finish("C", 1)
        self.assertEqual(self.board()["C"]["blocked"], [])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_withdraw(self):
        self.new("A")
        self.act("claim", "A", 0)
        self.act("submit", "A", 1)
        before = self.git("rev-parse", "coordination")
        self.act("withdraw", "A", 1, "Reviewer", fail=True)
        self.act("withdraw", "A", 0, fail=True)
        self.call(
            "withdraw",
            "A",
            "--epoch",
            "1",
            "--by",
            "Dev",
            "--base",
            "v1",
            "--evidence",
            "wrong",
            "--note",
            "撤回",
            fail=True,
        )
        self.assertEqual(self.git("rev-parse", "coordination"), before)
        self.act("withdraw", "A", 1)
        self.assertEqual(self.board()["A"]["status"], "open")
        self.act("accept", "A", 1, "Reviewer", fail=True)
        self.act("claim", "A", 1)
        self.act("submit", "A", 2)
        self.act("accept", "A", 1, "Reviewer", fail=True)
        self.act("accept", "A", 2, "Reviewer")
        self.assertEqual(self.board()["A"]["status"], "done")

    def test_released_assignment(self):
        for action in ("handoff", "return"):
            with self.subTest(action=action):
                self.new(action)
                self.act("claim", action, 0)
                if action == "return":
                    self.act("submit", action, 1)
                self.act(
                    action, action, 1, "Dev" if action == "handoff" else "Reviewer"
                )
                row = self.board()[action]
                self.assertEqual(row["status"], "open")
                self.assertEqual(row["owner"], "Dev")
                self.assertEqual(row["base"], "v1")
                self.assertEqual(row["evidence"], "r1" if action == "return" else "")
                self.assertFalse(row["assigned"])
                self.act("claim", action, 1, "Next")
                active = self.board()[action]
                self.assertEqual(
                    (active["epoch"], active["owner"], active["evidence"]),
                    (2, "Next", ""),
                )
                # Keep all other submission inputs valid so only the epoch is stale.
                submit = (
                    "submit",
                    action,
                    "--by",
                    "Next",
                    "--base",
                    "v1",
                    "--evidence",
                    "r1",
                    "--note",
                    "同一份候选",
                )
                self.call(*submit, "--epoch", "1", fail=True, error="轮次变化")
                self.call(*submit, "--epoch", "2")
                self.assertEqual(self.board()[action]["status"], "review")

    def test_approval(self):
        self.call("init", fail=True)
        self.new("source")
        self.new("SOURCE", fail=True)
        self.new("invalid", "missing", fail=True)
        self.act("claim", "source", 0)
        self.act("submit", "source", 1)
        for who in ("Dev", " dev ", "ＤＥＶ"):
            self.act("accept", "source", 1, who, True)
        self.act("accept", "source", 1, "Reviewer")
        self.assertEqual(self.board()["source"]["status"], "done")

    def test_remote(self):
        hub = self.path.parent / "hub"
        self.git("init", "--bare", "-q", hub)
        self.git("remote", "add", "origin", hub)
        self.git("push", "-q", "origin", "coordination")
        self.new("T")
        self.assertIn("T", self.board())
        self.git("remote", "set-url", "origin", str(hub) + "-offline")
        self.call("board", fail=True)
        self.new("bad", fail=True)
        self.git("remote", "set-url", "origin", hub)
        self.assertNotIn("bad", self.board())

    def test_attachment(self):
        hub = self.path.parent / "hub"
        self.git("init", "-q", "--bare", hub)
        self.git("remote", "add", "origin", hub)
        self.git("push", "-q", "origin", "coordination")
        self.new("A")
        self.act("claim", "A", 0)
        source = self.path / "素材.bin"
        source.write_bytes(b"\0binary\r\n\xff\n")
        submit = [
            "submit",
            "A",
            "--epoch",
            "1",
            "--by",
            "Dev",
            "--base",
            "v1",
            "--note",
            "test",
            "--file",
            source,
        ]
        self.call(*submit)
        digest = self.board()["A"]["evidence"]
        self.assertEqual(digest, cg.fingerprint(source.read_bytes()))
        self.new("B")
        self.act("claim", "B", 0)
        second = self.path / "copy.txt"
        second.write_text("some SQL", encoding="utf8")
        self.call("submit", "B", *submit[2:-1], second)
        # act supplies the placeholder r1, not A's attachment digest.
        ref = ("ls-remote", "--exit-code", "origin", "refs/heads/coordination")
        before = self.git(*ref)
        self.act("accept", "A", 1, "Reviewer", fail=True)
        self.assertEqual(self.git(*ref), before)
        self.assertEqual(self.board()["A"]["status"], "review")
        dest = self.path / "交接.bin"
        other = self.board()["B"]["evidence"]
        self.assertEqual(other, cg.fingerprint(second.read_bytes()))
        self.assertNotEqual(other, digest)
        self.call(
            "get", "A", "--epoch", "1", "--evidence", other, "--out", dest, fail=True
        )
        self.assertFalse(dest.exists())
        self.call("get", "A", "--epoch", "1", "--evidence", digest, "--out", dest)
        self.assertEqual(dest.read_bytes(), source.read_bytes())
        self.call("get", "B", "--out", dest, fail=True)
        self.assertEqual(dest.read_bytes(), source.read_bytes())
        self.call(
            "accept",
            "A",
            "--epoch",
            "1",
            "--by",
            "Reviewer",
            "--base",
            "v1",
            "--note",
            "ok",
            "--checked",
            "--evidence",
            digest,
        )
        self.assertEqual(self.board()["A"]["status"], "done")
        self.call("get", "B", "--out", self.path / "b.txt")
        self.assertEqual((self.path / "b.txt").read_bytes(), second.read_bytes())
        self.call(
            "reopen",
            "A",
            "--epoch",
            "1",
            "--by",
            "Reviewer",
            "--base",
            "v1",
            "--note",
            "recheck",
            "--checked",
            "--evidence",
            digest,
        )
        self.act("claim", "A", 1)
        self.call(
            "submit",
            "A",
            "--epoch",
            "2",
            "--by",
            "Dev",
            "--base",
            "v1",
            "--note",
            "same bytes",
            "--file",
            source,
        )
        current = self.board()["A"]
        self.assertEqual((current["epoch"], current["evidence"]), (2, digest))
        fresh = self.path / "round2.bin"
        self.call(
            "get", "A", "--epoch", "1", "--evidence", digest, "--out", fresh, fail=True
        )
        self.assertFalse(fresh.exists())
        self.call("get", "A", "--epoch", "2", "--evidence", digest, "--out", fresh)
        self.assertEqual(fresh.read_bytes(), source.read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
