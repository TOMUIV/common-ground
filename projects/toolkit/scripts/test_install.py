"""Use disposable homes, never the developer's personal clients."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import install


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.clients = list(install.CLIENTS)

    def test_lifecycle(self):
        preview = install.install(self.home, self.clients)
        self.assertFalse(list(self.home.iterdir()))
        active = install.install(self.home, self.clients, write=True)
        self.assertEqual(preview["sha256"], active["sha256"])
        self.assertEqual(len(active["locations"]), 3)
        for item in active["locations"]:
            self.assertEqual(item["verified"], "current")
            path = Path(item["path"])
            self.assertEqual(
                install.hashes(path), json.loads((path / install.STAMP).read_bytes())
            )
            self.assertIn(
                b"brief",
                subprocess.check_output(
                    [sys.executable, "-I", path / "cg.pyz", "layout", "--help"],
                    timeout=15,
                ),
            )
        second = install.install(self.home, self.clients, write=True)
        self.assertTrue(all(i["action"] == "current" for i in second["locations"]))
        retired = install.install(self.home, self.clients, write=True, remove=True)
        for item in retired["locations"]:
            self.assertFalse(Path(item["path"]).exists())
            self.assertTrue((Path(item["backup"]) / "SKILL.md").is_file())

    def test_local_edits(self):
        result = install.install(self.home, ["claude"], write=True)
        target = Path(result["locations"][0]["path"])
        (target / "SKILL.md").write_text("local edits")
        for remove in (False, True):
            with self.assertRaisesRegex(ValueError, "modifications"):
                install.install(
                    self.home, self.clients, write=True, remove=remove, legacy=True
                )
        self.assertEqual((target / "SKILL.md").read_text(), "local edits")
        self.assertFalse((self.home / ".agents").exists())

    def test_legacy(self):
        active = install.install(self.home, ["codex"], write=True)
        target = Path(active["locations"][0]["path"])
        (target / install.STAMP).unlink()
        (target / "portable.md").write_text("old")
        with self.assertRaisesRegex(ValueError, "Unmanaged"):
            install.install(self.home, ["codex"], write=True)
        updated = install.install(self.home, ["codex"], write=True, legacy=True)
        entry = updated["locations"][0]
        self.assertEqual(entry["verified"], "current")
        self.assertEqual((Path(entry["backup"]) / "portable.md").read_text(), "old")

    def test_alias(self):
        target = self.home / ".config/opencode/skills"
        target.mkdir(parents=True)
        folder = self.home / ".agents"
        folder.mkdir()
        (folder / "skills").symlink_to(target, target_is_directory=True)
        self.assertEqual(
            list(install.destinations(self.home, self.clients[:2])),
            [target / install.NAME],
        )
