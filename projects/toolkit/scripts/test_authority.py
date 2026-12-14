"""Disposable signing keys. Only synthetic local repositories."""

import json
import subprocess
import unittest
from pathlib import Path

import authority
import cg
import test_decide


class Signed(unittest.TestCase):
    git = test_decide.Decisions.git
    call = test_decide.Decisions.call
    dump = test_decide.Decisions.dump

    def setUp(self):
        test_decide.Decisions.setUp(self)
        self.key = self.path.parent / "key"
        self.policy = self.path.parent / "policy.json"
        self.sig = self.path.parent / "answer.sig"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.key)],
            check=True,
            timeout=15,
            capture_output=True,
        )
        pub = " ".join(Path(str(self.key) + ".pub").read_text().split()[:2])
        self.rules = {
            "project": "School",
            "members": {"Lead": {"key": pub, "tasks": ["MAP", "API"]}},
        }
        self.write_policy()
        self.sign()

    def write_policy(self):
        self.policy.write_bytes(json.dumps(self.rules).encode())

    def sign(self):
        self.dump()
        res = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "sign",
                "-f",
                str(self.key),
                "-n",
                "cg.v1.School.Lead",
            ],
            input=self.file.read_bytes(),
            check=True,
            capture_output=True,
            timeout=15,
        )
        self.sig.write_bytes(res.stdout)

    def execute(self, **kw):
        return authority.run(self.path, self.file, self.sig, self.policy, "Lead", **kw)

    def denied(self, **kw):
        before = cg.read()[1]
        with self.assertRaises(ValueError):
            self.execute(**kw)
        self.assertEqual(cg.read()[1], before)

    def verify_embedded(self, rev):
        return authority.run(self.path, None, None, self.policy, "Lead", commit=rev)

    def test_embed_consent(self):
        plain = self.execute()
        shared = self.execute(embed=True)
        self.assertNotEqual(plain, shared)
        self.denied(embed=True, apply=plain)
        self.denied(apply=shared)
        rev = self.execute(apply=plain)
        with self.assertRaisesRegex(ValueError, "缺少唯一"):
            self.verify_embedded(rev)
        self.assertEqual(self.execute(commit=rev), rev)

    def test_embed_receipt(self):
        self.file.write_bytes(b"\xef\xbb\xbf" + self.file.read_bytes() + b" " * 40000)
        self.sig.write_bytes(
            subprocess.run(
                [
                    "ssh-keygen",
                    "-Y",
                    "sign",
                    "-f",
                    str(self.key),
                    "-n",
                    "cg.v1.School.Lead",
                ],
                input=self.file.read_bytes(),
                capture_output=True,
                check=True,
                timeout=15,
            ).stdout
        )
        rev = self.execute(embed=True, apply=self.execute(embed=True))
        self.assertEqual(
            authority.embedded(rev), (self.file.read_bytes(), self.sig.read_bytes())
        )
        self.assertEqual(self.verify_embedded(rev), rev)
        with self.assertRaises(ValueError):
            authority.run(self.path, self.file, None, self.policy, "Lead", commit=rev)
        self.rules["members"]["Lead"]["tasks"] = ["MAP"]
        self.write_policy()
        with self.assertRaisesRegex(ValueError, "未授权"):
            self.verify_embedded(rev)

    def test_embed_changed(self):
        rev = self.execute(embed=True, apply=self.execute(embed=True))
        raw, sig = authority.embedded(rev)
        proof = authority.envelope(raw, sig)
        for text in (
            authority.envelope(raw + b" ", sig),
            proof + "\n" + proof,
            proof + "!",
            proof + "\nother",
        ):
            changed = self.git(
                "commit-tree", rev + "^{tree}", "-p", self.tip, "-m", text
            )
            with self.assertRaises(ValueError):
                self.verify_embedded(changed)
        with self.assertRaises(ValueError):
            authority.envelope(raw, sig + b"unexpected")
        self.assertEqual(cg.read()[1], rev)

    def test_delivery(self):
        token = self.execute()
        self.assertEqual(self.tip, cg.read()[1])
        rev = self.execute(apply=token)
        self.assertEqual(self.execute(commit=rev), rev)
        self.denied(apply=token)
        self.denied(commit=self.tip)
        self.data["answers"][0]["answer"] = "different"
        self.sign()
        self.denied(commit=rev)

    def test_extra_file_and_merge(self):
        rev = self.execute(apply=self.execute())
        self.git("read-tree", rev)
        blob = self.git("rev-parse", rev + ":events.jsonl")
        self.git("update-index", "--add", "--cacheinfo", "100644," + blob + ",extra")
        tree = self.git("write-tree")
        extra = self.git("commit-tree", tree, "-p", self.tip, "-m", "extra")
        merge = self.git(
            "commit-tree", rev + "^{tree}", "-p", self.tip, "-p", extra, "-m", "merge"
        )
        self.denied(commit=extra)
        self.denied(commit=merge)
        self.assertEqual(self.execute(commit=rev), rev)

    def test_gitlink(self):
        rev = self.execute(apply=self.execute())
        self.git("config", "diff.ignoreSubmodules", "all")
        self.git("read-tree", rev)
        self.git(
            "update-index", "--add", "--cacheinfo", "160000," + self.tip + ",module"
        )
        tree = self.git("write-tree")
        other = self.git("commit-tree", tree, "-p", self.tip, "-m", "module")
        self.denied(commit=other)
        self.assertEqual(self.execute(commit=rev), rev)

    def test_replacement(self):
        rev = self.execute(apply=self.execute())
        unrelated = self.git(
            "commit-tree", self.tip + "^{tree}", "-p", self.tip, "-m", "empty"
        )
        self.git("replace", unrelated, rev)
        self.assertEqual(
            self.git("rev-parse", unrelated + "^{tree}"),
            self.git("rev-parse", rev + "^{tree}"),
        )
        self.assertEqual(cg.load_events(unrelated), cg.load_events(self.tip))
        self.denied(commit=unrelated)
        self.assertEqual(self.execute(commit=rev), rev)

    def test_policy_location_and_pending_change(self):
        inside = self.path / "not-trusted.json"
        inside.write_bytes(self.policy.read_bytes())
        with self.assertRaisesRegex(ValueError, "仓库外"):
            authority.run(self.path, self.file, self.sig, inside, "Lead")
        token = self.execute()
        self.call("note", "DOC", "--by", "Lin", "--epoch", "1", "--note", "unrelated")
        self.denied()
        self.denied(apply=token)

    def test_authority(self):
        token = self.execute()
        self.rules["project"] = "Different"
        self.write_policy()
        self.denied()
        self.rules["project"] = "School"
        member = self.rules["members"]["Lead"]
        member["tasks"] = ["MAP"]
        self.write_policy()
        self.denied(apply=token)
        member["tasks"].append("API")
        self.rules["members"]["Peer"] = member
        self.write_policy()
        self.denied(apply=token)
        with self.assertRaises(ValueError):
            authority.run(self.path, self.file, self.sig, self.policy, "Peer")
        self.sig.write_bytes(b"invalid")
        self.denied()

    def test_packet(self):
        self.file.write_bytes(self.file.read_bytes() + b" ")
        self.denied()
        for key, val in [("question", "wrong"), ("epoch", 2), ("mode", "other")]:
            item = self.data["answers"][0]
            old = item[key]
            item[key] = val
            self.sign()
            self.denied()
            item[key] = old

    def test_audit_root(self):
        rev = self.execute(apply=self.execute())
        sub = self.path / "nested"
        sub.mkdir()
        inside = self.path / "policy.json"
        inside.write_bytes(self.policy.read_bytes())
        for flags in ({}, {"apply": "wrong"}, {"commit": rev}):
            with self.assertRaisesRegex(ValueError, "工作树顶层"):
                authority.run(sub, self.file, self.sig, inside, "Lead", **flags)
        with self.assertRaisesRegex(ValueError, "仓库外"):
            authority.run(self.path, self.file, self.sig, inside, "Lead", commit=rev)
        self.assertEqual(self.execute(commit=rev), rev)

    def test_single_checkpoint(self):
        self.data["source"] = "f" * len(self.tip)
        self.sign()
        self.denied()
        del self.data["source"]
        self.data["tip"] = "f" * len(self.tip)
        self.sign()
        self.denied()

    def test_wrong_key(self):
        key2 = self.path.parent / "other"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key2)],
            check=True,
            timeout=15,
            capture_output=True,
        )
        self.rules["members"]["Lead"]["key"] = " ".join(
            Path(str(key2) + ".pub").read_text().split()[:2]
        )
        self.write_policy()
        self.denied()


if __name__ == "__main__":
    unittest.main()
