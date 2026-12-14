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

        dest = self.path / ".git/cg-local/board.html"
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
        dest.write_bytes(b"private")
        result = cli("note", "Task", "--epoch", "0", "--by", "Worker", "--note", "new")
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
