"""Read receipts for direct input files in isolated Git repositories."""

import unittest

import bridge
import cg
import test_runtime


class Inputs(unittest.TestCase):
    setUp = test_runtime.Runtime.setUp
    git = test_runtime.Runtime.git
    call = test_runtime.Runtime.call
    new = test_runtime.Runtime.new

    def source(self, epoch, text):
        writer = bridge.Session(self.path, "Source", "work")
        common = {"task": "A", "note": "source", "base": "v1"}
        writer.call("update", dict(common, op="claim", epoch=epoch - 1))
        src = self.path / "input.txt"
        src.write_bytes(text.encode())
        self.call(
            "submit",
            "A",
            "--by",
            "Source",
            "--epoch",
            str(epoch),
            "--base",
            "v1",
            "--note",
            "source",
            "--file",
            src,
        )
        ref = cg.fingerprint(text.encode())
        self.call(
            "accept",
            "A",
            "--epoch",
            str(epoch),
            "--by",
            "Checker",
            "--base",
            "v1",
            "--evidence",
            ref,
            "--checked",
            "--note",
            "verified",
        )
        return ref

    def start(self):
        self.new("B", "A")
        self.dev = bridge.Session(self.path, "Dev", "work")
        self.job = {"task": "B", "base": "report", "note": "derived"}

    def claim(self):
        self.dev.call("update", dict(self.job, op="claim", epoch=0))

    def submit(self, text):
        return self.dev.call(
            "update", dict(self.job, op="submit", epoch=1, content=text)
        )

    def denied(self):
        before = cg.read()[1]
        with self.assertRaisesRegex(ValueError, "inspect.*A"):
            self.submit("stale")
        self.assertEqual(cg.read()[1], before)

    def test_review_pages_and_return(self):
        self.source(1, "x" * 17000)
        self.start()
        self.claim()
        a = dict(task="A", epoch=1)
        b = dict(task="B", epoch=1)

        def finish(s):
            page = s.call("inspect", a)
            s.call("inspect", dict(a, offset=page["nextOffset"]))

        finish(self.dev)
        self.submit("report")
        peer = bridge.Session(self.path, "Peer", "review")
        rev = peer.call("inspect", b)["revision"]
        action = dict(b, op="accept", revision=rev, note="checked")
        tip = cg.read()[1]
        offset = peer.call("inspect", a)["nextOffset"]
        with self.assertRaisesRegex(ValueError, "inspect A"):
            peer.call("review", action)
        self.assertEqual(tip, cg.read()[1])
        peer.call("inspect", dict(a, offset=offset))
        self.assertEqual(peer.call("review", action)["status"], "done")

    def test_return_without_input(self):
        self.source(1, "14")
        self.start()
        self.claim()
        self.dev.call("inspect", dict(task="A", epoch=1))
        self.submit("invalid")
        peer = bridge.Session(self.path, "Peer", "review")
        b = dict(task="B", epoch=1)
        rev = peer.call("inspect", b)["revision"]
        peer.call("review", dict(b, op="return", revision=rev, note="wrong format"))

    def test_changed_before_claim(self):
        old = self.source(1, "14")
        self.start()
        self.dev.call("inspect", {"task": "A", "epoch": 1})
        self.call(
            "reopen",
            "A",
            "--epoch",
            "1",
            "--by",
            "Checker",
            "--base",
            "v1",
            "--evidence",
            old,
            "--checked",
            "--note",
            "replace",
        )
        self.source(2, "28")
        before = cg.read()[1]
        with self.assertRaisesRegex(ValueError, "Before claim inspect A"):
            self.claim()
        self.assertEqual(cg.read()[1], before)
        self.dev.call("inspect", {"task": "A", "epoch": 2})
        self.claim()
        self.assertEqual(self.submit("56")["status"], "review")

    def test_incomplete_and_resume(self):
        self.source(1, "x" * 17000)
        self.start()
        self.claim()
        first = self.dev.call("inspect", {"task": "A", "epoch": 1})
        self.assertIsNotNone(first["nextOffset"])
        self.denied()
        self.dev.call(
            "inspect", {"task": "A", "epoch": 1, "offset": first["nextOffset"]}
        )
        self.dev = bridge.Session(self.path, "Dev", "work")
        self.denied()
        self.dev.call("inspect", {"task": "A", "epoch": 1})
        self.dev.call(
            "inspect", {"task": "A", "epoch": 1, "offset": first["nextOffset"]}
        )
        self.assertEqual(self.submit("ok")["status"], "review")

    def test_last_page_decisions(self):
        self.source(1, "14")
        self.start()
        self.claim()
        a = dict(task="A", epoch=1)
        b = dict(task="B", epoch=1)
        self.dev.call("inspect", a)
        self.submit("数" * 6000)
        peer = bridge.Session(self.path, "Peer", "review")
        peer.call("inspect", a)
        page = peer.call("inspect", b)
        last = peer.call("inspect", dict(b, offset=page["nextOffset"]))
        peer.call("review", dict(b, op="accept", revision=last["revision"], note="ok"))

        def decide(unit):
            self.call("ask", "A", "--by", "Dev", "--epoch", "1", "--note", "unit?")
            self.call(
                "resolve",
                "A",
                "--by",
                "Lead",
                "--epoch",
                "1",
                "--checked",
                "--question",
                "unit?",
                "--note",
                unit,
            )

        decide("kg")
        first = peer.call("inspect", b)
        self.assertEqual(first["decisionSources"], ["A"])
        self.assertNotIn("sourceDecisions", first)
        decide("g")
        with self.assertRaisesRegex(ValueError, "Restart"):
            peer.call("inspect", dict(b, offset=first["nextOffset"]))
        first = peer.call("inspect", b)
        last = peer.call("inspect", dict(b, offset=first["nextOffset"]))
        expected = peer.call("inspect", a)
        self.assertEqual(
            last["sourceDecisions"],
            {"A": {"epoch": 1, "decision": expected["decision"]}},
        )
        self.assertEqual(expected["decision"]["answer"], "g")
        self.assertNotIn("sourceDecisions", expected)

    def test_inline_limit(self):
        board = {key: {"epoch": 1} for key in ("A", "B")}
        latest = {"A": (1, {"answer": "kg"}), "B": (2, {"answer": "重" * 800})}
        self.assertEqual(bridge.inline_decisions(["A", "B"], latest, board), {})
        self.assertEqual(bridge.inline_decisions([], latest, board), {})
        self.assertIn("sourceDecisions", bridge.inline_decisions(["A"], latest, board))

    def test_decision_and_note(self):
        self.source(1, "14")
        self.start()
        self.claim()
        self.dev.call("inspect", {"task": "A", "epoch": 1})
        self.call("ask", "A", "--by", "Dev", "--epoch", "1", "--note", "unit?")
        self.call(
            "resolve",
            "A",
            "--by",
            "Lead",
            "--epoch",
            "1",
            "--checked",
            "--question",
            "unit?",
            "--note",
            "kg",
        )
        self.denied()
        page = self.dev.call("inspect", {"task": "A", "epoch": 1})
        self.assertEqual(page["decision"]["answer"], "kg")
        self.call("note", "A", "--by", "Dev", "--epoch", "1", "--note", "thanks")
        self.assertEqual(self.submit("14 kg")["status"], "review")
