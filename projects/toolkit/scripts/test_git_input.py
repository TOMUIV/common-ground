import unittest

import bridge
import test_commit_review


class GitInput(unittest.TestCase):
    setUp = test_commit_review.Review.setUp
    new = test_commit_review.Review.new
    call = test_commit_review.Review.call
    git = test_commit_review.Review.git
    commit = test_commit_review.Review.commit

    def approve(self):
        self.call(
            "accept",
            "A",
            "--epoch",
            "1",
            "--by",
            "Peer",
            "--note",
            "ok",
            "--checked",
            "--base",
            self.base[:8],
            "--evidence",
            self.head,
        )
        self.new("B", "A")

    def session(self, ref=None, path="file", epoch="1"):
        return bridge.Session(
            self.path,
            "Writer",
            "work",
            input_files=[("A", epoch, ref or self.head, path)],
        )

    def test_bound(self):
        s = self.session()
        with self.assertRaisesRegex(ValueError, "Only accepted"):
            s.call("inspect", self.key)
        self.approve()
        old = self.session(self.base)
        claim = {
            "op": "claim",
            "task": "B",
            "base": "bill",
            "epoch": 0,
            "note": "start",
        }
        for bad in (
            old,
            self.session(epoch="2"),
            bridge.Session(self.path, "Writer", "work"),
        ):
            with self.assertRaisesRegex(ValueError, "input-file"):
                bad.call("inspect", self.key)
            with self.assertRaisesRegex(ValueError, "input-file"):
                bad.call("update", claim)
        self.commit(b"newer secret")
        s.call("update", claim)
        submit = dict(claim, op="submit", epoch=1, content="result")
        with self.assertRaisesRegex(ValueError, "inspect A"):
            s.call("update", submit)
        with self.assertRaises(ValueError):
            s.call("inspect", dict(self.key, path="Hidden"))
        page = s.call("inspect", self.key)
        self.assertEqual(page["content"].strip(), "变更")
        self.assertEqual(page["inputCommit"], self.head)
        self.assertEqual(page["inputPath"], "file")
        self.assertEqual(s.call("update", submit)["status"], "review")
        reviewer = bridge.Session(
            self.path, "Audit", "review", input_files=[("A", "1", self.head, "file")]
        )
        candidate = reviewer.call("inspect", {"task": "B", "epoch": 1})
        accept = {
            "task": "B",
            "epoch": 1,
            "op": "accept",
            "revision": candidate["revision"],
            "note": "ok",
        }
        with self.assertRaisesRegex(ValueError, "Before accept inspect A"):
            reviewer.call("review", accept)
        reviewer.call("inspect", self.key)
        self.assertEqual(reviewer.call("review", accept)["status"], "done")

    def test_exact(self):
        self.approve()
        for name in (
            "../file",
            "file/..",
            "/file",
            "./file",
            "file:foo",
            "file\\name",
            "*",
            "missing",
        ):
            with self.assertRaises(ValueError):
                self.session(path=name).call("inspect", self.key)
        pin = ("A", "1", self.head, "file")
        with self.assertRaises(ValueError):
            bridge.file_pins([pin, pin])
        with self.assertRaises(ValueError):
            bridge.Session(
                self.path, "Peer", "review", input_files=[pin], commit_review=self.scope
            )
        for content in (b"a" * 65537, b"binary\0", b"\xff"):
            ref = self.commit(content)
            with self.assertRaises(ValueError):
                bridge.git_input((1, ref, "file"))

    def test_reopen_and_pages(self):
        self.approve()
        old = self.session()
        old.call("inspect", self.key)
        self.call(
            "reopen",
            "A",
            "--by",
            "Peer",
            "--epoch",
            "1",
            "--base",
            self.base[:8],
            "--checked",
            "--evidence",
            self.head,
            "--note",
            "change",
        )
        new = self.commit(b"m" * 17500)
        for op, epoch, actor in (
            ("claim", 1, "Dev"),
            ("submit", 2, "Dev"),
            ("accept", 2, "Peer"),
        ):
            self.call(
                op,
                "A",
                "--by",
                actor,
                "--epoch",
                str(epoch),
                "--base",
                self.head,
                "--evidence",
                new,
                "--note",
                "next",
                "--checked",
            )
        claim = {
            "op": "claim",
            "task": "B",
            "base": "order",
            "epoch": 0,
            "note": "start",
        }
        with self.assertRaisesRegex(ValueError, "input-file"):
            old.call("update", claim)
        s = self.session(ref=new, epoch="2")
        s.call("update", claim)
        first = s.call("inspect", {"task": "A", "epoch": 2})
        self.assertIsNotNone(first["nextOffset"])
        submit = dict(claim, op="submit", epoch=1, content="final")
        with self.assertRaisesRegex(ValueError, "inspect A"):
            s.call("update", submit)
        last = s.call(
            "inspect", {"task": "A", "epoch": 2, "offset": first["nextOffset"]}
        )
        self.assertIsNone(last["nextOffset"])
        self.assertEqual(first["content"] + last["content"], "m" * 17500)
        self.assertEqual(s.call("update", submit)["status"], "review")
