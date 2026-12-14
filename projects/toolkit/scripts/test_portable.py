import json
import subprocess
import sys
import unittest
import zipfile

import portable
import test_cg


class Portable(unittest.TestCase):
    git = test_cg.Cli.git
    call = test_cg.Cli.call
    setUp = test_cg.Cli.setUp

    def test_desktop(self):
        from pathlib import Path
        import desktop

        package = self.path / "cg.pyz"
        portable.build(package)
        home = str(self.path.parent)
        env = dict(self.env, HOME=home, USERPROFILE=home)
        def run(*args):
            return subprocess.run([sys.executable, "-I", "-X", "utf8", package,
                                   *args, "--repo", self.path], env=env, timeout=25,
                                  capture_output=True, encoding="utf8")

        self.assertEqual(run("panel").returncode, 0)
        self.assertFalse((self.path.parent / ".common-ground").exists())
        dest = Path(run("panel", "--desktop").stdout.strip())
        self.assertTrue(dest.is_relative_to(self.path.parent / ".common-ground"))
        self.assertEqual(run("new", "T", "--goal", "m/test", "--by", "Dev",
                             "--note", "private").returncode, 0)
        body = dest.read_text(encoding="utf8")
        self.assertIn(self.git("rev-parse", "coordination")[:9], body)
        self.assertNotIn("private", body)
        self.assertIn("已验收 0 项", body)
        self.assertNotIn("最近验收", body)
        self.assertNotIn("m/test", body)
        for op in ("claim", "submit", "accept"):
            result = run(op, "T", "--by", "Reviewer" if op == "accept" else "Dev",
                         "--epoch", "0" if op == "claim" else "1", "--base", "v1",
                         "--evidence", "r1", "--checked", "--note", "check")
            self.assertEqual(result.returncode, 0, result.stderr)
            body = dest.read_text(encoding="utf8")
            self.assertIn("m/test", body)
            self.assertIn({"claim": "进行中", "submit": "待复核 ·", "accept": "最近验收"}[op], body)
            self.assertIn("已验收 1 项" if op == "accept" else "已验收 0 项", body)
            if op != "accept":
                self.assertNotIn("最近验收", body)
        self.assertNotIn("\n", desktop.literal("x\n![img](url)"))
        self.assertEqual(desktop.literal(chr(96)+"|").count(chr(96)), 2)
        dest.write_text("my edit", encoding="utf8")
        self.assertNotEqual(run("panel", "--desktop").returncode, 0)
        self.assertEqual(dest.read_text(encoding="utf8"), "my edit")
        self.assertNotEqual(run("panel", "--desktop", "--member", "Dev").returncode, 0)

    def test_member_scope_after_review_and_release(self):
        package = self.path / "cg.pyz"
        portable.build(package)
        for action in ("handoff", "return", "accept"):
            test_cg.Cli.new(self, action)
            test_cg.Cli.act(self, "claim", action, 0)
            if action != "handoff":
                test_cg.Cli.act(self, "submit", action, 1)
            test_cg.Cli.act(self, action, action, 1,
                            "Dev" if action == "handoff" else "Reviewer")
        result = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-X", "utf8", package, "panel",
             "--repo", self.path, "--member", "Dev"],
            cwd=self.path, env=self.env, timeout=25))
        self.assertEqual([t["id"] for t in result["tasks"]], ["accept"])
        self.assertEqual(result["members"], [])
        self.assertEqual(result["holding"], 0)

    def test_mirror(self):
        package = self.path / "test.pyz"
        portable.build(package)

        def cli(*args):
            return subprocess.run(
                [sys.executable, "-I", "-X", "utf8", package, *args, "--repo", "."],
                cwd=self.path,
                env=self.env,
                capture_output=True,
                encoding="utf8",
                timeout=30,
            )

        dest = self.path / ".git/cg-local/status.json"
        self.assertNotEqual(cli("mirror").returncode, 0)
        self.assertFalse(dest.exists())
        self.assertEqual(cli("mirror", "--enable").returncode, 0)
        before = self.git("rev-parse", "coordination")
        self.assertIn(before, dest.read_text(encoding="utf8"))
        args = ("--goal", "module/item", "--by", "Worker", "--note", "demo")
        self.assertEqual(cli("new", "Task", *args).returncode, 0)
        self.assertIn(
            self.git("rev-parse", "coordination"), dest.read_text(encoding="utf8")
        )
        self.assertFalse((dest.parent / "board.html").exists())
        self.assertNotIn("history", json.loads(dest.read_bytes()))
        self.assertEqual(
            json.loads(cli("panel", "--module", "module").stdout)["matching"], 1
        )
        self.assertEqual(
            json.loads(cli("panel", "--member", "Worker").stdout)["matching"], 0
        )
        self.assertEqual(
            cli(
                "claim",
                "Task",
                "--by",
                "Worker",
                "--epoch",
                "0",
                "--base",
                "v1",
                "--check",
                "20",
                "--ttl",
                "60",
                "--note",
                "go",
            ).returncode,
            0,
        )
        self.assertEqual(
            json.loads(cli("panel", "--member", "Worker").stdout)["holding"], 1
        )
        result = cli(
            "submit",
            "Task",
            "--by",
            "Worker",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--evidence",
            "demo",
            "--note",
            "ready",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        reviewed = json.loads(cli("panel", "--member", "Worker").stdout)
        self.assertEqual(reviewed["matching"], 1)
        self.assertEqual(reviewed["holding"], 0)
        self.assertEqual(reviewed["tasks"][0]["status"], "review")
        dest.write_bytes(b"private")
        result = cli("note", "Task", "--epoch", "1", "--by", "Worker", "--note", "new")
        self.assertEqual(result.returncode, 0)
        self.assertIn("mirror", result.stderr)
        self.assertEqual(dest.read_bytes(), b"private")
        self.assertFalse((self.path / "board.html").exists())

    def test_standalone(self):
        package = self.path / "项目 工具.pyz"
        self.assertEqual(
            portable.build(package), portable.build(self.path / "copy.pyz")
        )
        with self.assertRaises(FileExistsError):
            portable.build(package)
        with zipfile.ZipFile(package) as bundle:
            self.assertEqual(bundle.namelist(), ["__main__.py", *portable.FILES])

        def cli(*args):
            return subprocess.run(
                [sys.executable, "-I", "-X", "utf8", package, *args],
                cwd=self.path,
                env=self.env,
                capture_output=True,
                encoding="utf8",
                timeout=25,
            )

        before = self.git("rev-parse", "coordination")
        for args in [
            ("new", "A", "--goal", "A", "--by", "X", "--note", "test"),
            ("results", "file.html", "A=" + "a" * 40),
        ]:
            r = cli(*args)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--repo", r.stderr)
        self.assertEqual(before, self.git("rev-parse", "coordination"))
        r = cli("board", "--repo", ".", "--json")
        self.assertEqual(json.loads(r.stdout)["tip"], before)
        r = cli("board", "--repo", ".", "--html", "board.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(
            "Common Ground snapshot",
            (self.path / "board.html").read_text(encoding="utf8"),
        )
        for mode in ["bridge", "decide", "receipt", "results", "authority", "guard"]:
            r = cli(mode, "--help")
            self.assertEqual(r.returncode, 0, r.stderr)
