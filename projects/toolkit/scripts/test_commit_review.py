import os
import unittest
from unittest.mock import patch

import bridge
import cg
import test_cg


class Review(unittest.TestCase):
    call = test_cg.Cli.call
    git = test_cg.Cli.git
    new = test_cg.Cli.new

    def setUp(self):
        test_cg.Cli.setUp(self)
        for ctx in (
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.base = self.commit(b"before\n")
        self.head = self.commit("变更\n".encode())
        self.scope = ["A", "1", self.base, self.head]
        self.new("Hidden")
        self.new("A")
        self.call(
            "claim",
            "A",
            "--epoch",
            "0",
            "--by",
            "Dev",
            "--note",
            "start",
            "--base",
            self.base[:8],
        )
        self.call(
            "submit",
            "A",
            "--epoch",
            "1",
            "--by",
            "Dev",
            "--base",
            self.base[:8],
            "--evidence",
            self.head,
            "--note",
            "check",
        )
        self.key = dict(task="A", epoch=1)

    def commit(self, data):
        (self.path / "file").write_bytes(data)
        self.git("add", "file")
        self.git("commit", "-qm", "edit")
        return self.git("rev-parse", "HEAD")

    def session(self, scope=None):
        return bridge.Session(
            self.path, "Peer", "review", commit_review=scope or self.scope
        )

    def test_branch_receipt(self):
        import receipt

        prior = self.git("rev-parse", "coordination^")

        def verify(branch):
            return receipt.verify(self.path, "A", "Dev", prior, branch)

        self.assertEqual(verify(None)["result"], "external")

        def strict(branch):
            return receipt.verify(
                self.path, "A", "Dev", prior, branch, require_tip=True
            )

        with self.assertRaises(ValueError):
            strict(None)
        self.assertTrue(strict("main")["candidateAtTip"])
        self.assertEqual(strict("coordination")["result"], "off-branch")
        self.git("branch", "old", self.base)
        self.assertEqual(verify("old")["result"], "off-branch")
        self.commit(b"later")
        result = verify("main")
        self.assertEqual(result["result"], "submitted")
        self.assertFalse(result["candidateAtTip"])
        self.assertEqual(strict("main")["result"], "different-tip")
        self.assertEqual(strict("old")["result"], "off-branch")
        self.assertEqual(result["baseCommit"], self.base)
        self.assertEqual(result["evidence"], self.head)
        self.assertEqual(result["branchTip"], self.git("rev-parse", "main"))
        for name in ("main^", "absent", ".."):
            with self.assertRaises(ValueError):
                verify(name)

    def test_scope_metadata(self):
        s = self.session()
        expected = {
            "kind": "candidate-diff",
            "baseCommit": self.base,
            "candidateCommit": self.head,
            "includesLaterChanges": False,
        }
        self.commit(b"newer")
        self.assertEqual(s.call("board", {})["reviewScope"], expected)
        self.assertEqual(s.call("inspect", self.key)["reviewScope"], expected)
        self.assertNotIn(
            "reviewScope", bridge.Session(self.path, "Observer").call("board", {})
        )

    def test_pages(self):
        from unittest.mock import patch

        s = self.session()
        text = "中文abc" * 10000
        with patch.object(bridge, "commit_diff", return_value=text):
            page = s.call("inspect", self.key)
            full = page["content"]
            self.assertTrue(page["nextOffset"])
            with self.assertRaises(ValueError):
                s.call(
                    "review",
                    dict(
                        **self.key, revision=self.head[:12], op="accept", note="early"
                    ),
                )
            with self.assertRaises(ValueError):
                s.call("inspect", dict(**self.key, offset=42))
            while page["nextOffset"]:
                page = s.call("inspect", dict(**self.key, offset=page["nextOffset"]))
                full += page["content"]
            self.assertEqual(full, text)
            self.assertIn("A", s.seen)

    def test_scope(self):
        s = self.session()
        self.assertEqual(set(s.tools), {"board", "inspect", "review"})
        self.assertEqual([e["id"] for e in s.call("board", {})["tasks"]], ["A"])
        with self.assertRaises(ValueError):
            s.call("board", {"task": "Hidden"})
        with self.assertRaises(ValueError):
            s.call("update", {})
        with self.assertRaises(ValueError):
            self.session(["A", "2", self.base, self.head]).call("board", {})
        with self.assertRaises(ValueError):
            self.session(["A", "1", self.base, "HEAD"])
        with self.assertRaises(ValueError):
            bridge.Session(self.path, "Peer", "both", commit_review=self.scope)
        with self.assertRaises(ValueError):
            bridge.Session(self.path, "Peer").call("inspect", self.key)

    def test_review(self):
        s = self.session()
        review = dict(**self.key, op="accept", revision=self.head[:12], note="ok")
        with self.assertRaises(ValueError):
            s.call("review", review)
        self.commit(b"future\n")
        diff = s.call("inspect", self.key)
        self.assertIn("+变更", diff["content"])
        self.assertNotIn("future", diff["content"])
        self.assertEqual(diff["revision"], self.head[:12])
        self.call(
            "note", "A", "--by", "Owner", "--epoch", "1", "--note", "please recheck"
        )
        with self.assertRaises(ValueError):
            s.call("review", review)
        s.call("inspect", self.key)
        self.assertEqual(s.call("review", review)["status"], "done")
        self.assertEqual(cg.read()[2][-1]["evidence"], self.head)

    def test_offline(self):
        import receive

        snapshot = cg.read()
        s = self.session()
        s.call("inspect", self.key)
        receipt = s.call(
            "review",
            dict(**self.key, op="return", revision=self.head[:12], note="needs test"),
        )["commit"]
        # Model a separate offline checkout by keeping both commits in the object store.
        self.git("update-ref", "refs/heads/coordination", snapshot[1], receipt)
        self.new("Other")
        current = cg.read()[1]
        with self.assertRaises(ValueError):
            receive.receive(self.path, receipt, "A", "Dev")
        receive.receive(self.path, receipt, "A", "Peer")
        self.assertEqual(cg.read()[1], current)
        merge = receive.receive(self.path, receipt, "A", "Peer", True)
        self.assertEqual(self.git("rev-parse", merge + "^2"), receipt)
        self.assertEqual(self.git("rev-parse", merge + "^1"), current)
        self.assertEqual(cg.project(cg.read()[2])["A"]["status"], "open")
        with self.assertRaises(ValueError):
            receive.receive(self.path, receipt, "A", "Peer", True)

    def test_offline_changed_task(self):
        import receive
        import review_queue

        before = cg.read()[1]
        rows = review_queue.queue(self.path, before)["items"]
        self.assertEqual(
            [(e["task"], e["state"], e["base"]) for e in rows],
            [("A", "diff", self.base)],
        )
        s = self.session()
        s.call("inspect", self.key)
        receipt = s.call(
            "review", dict(**self.key, op="accept", revision=self.head[:12], note="ok")
        )["commit"]
        self.git("update-ref", "refs/heads/coordination", before, receipt)
        self.call(
            "note", "A", "--by", "Dev", "--epoch", "1", "--note", "changed premise"
        )
        tip = cg.read()[1]
        with self.assertRaises(ValueError):
            receive.receive(self.path, receipt, "A", "Peer", True)
        self.assertEqual(cg.read()[1], tip)

    def test_binary_large_and_reverse(self):
        for raw in (b"\0binary", b"x" * 70000):
            ref = self.commit(raw)
            with self.assertRaises(ValueError):
                bridge.commit_diff(
                    ["A", "1", self.base, ref],
                    dict(id="A", epoch=1, base=self.base, evidence=ref),
                )
        with self.assertRaises(ValueError):
            bridge.commit_diff(
                ["A", "1", self.head, self.base],
                dict(id="A", epoch=1, base=self.head, evidence=self.base),
            )


if __name__ == "__main__":
    unittest.main()
