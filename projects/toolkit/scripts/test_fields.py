import unittest

import bridge
import cg
import test_runtime


class Fields(unittest.TestCase):
    setUp = test_runtime.Runtime.setUp
    git = test_runtime.Runtime.git
    call = test_runtime.Runtime.call
    new = test_runtime.Runtime.new

    def test_parser(self):
        for bad in [
            "",
            "x=int,x=str",
            "a=number",
            "x=int,",
            "1=int",
            "a b=str",
            "a" * 49 + "=int",
            ",".join(f"x{i}=int" for i in range(33)),
        ]:
            with self.assertRaises(ValueError):
                cg.field_types(bad)
        cg.check_json("a=int,b=bool,c=str", b'{"b":false,"a":-3,"c":"ok"}')
        for data in [
            None,
            b"[]",
            b"{}",
            b'{"a":1.0}',
            b'{"a":true}',
            b'{"a":1,"a":1}',
            b'{"a":NaN}',
            b'{"a":1,"b":0}',
            b'{"a":1}xx',
            b"\xff",
            b"[" * 1100 + b"]" * 1100,
        ]:
            with self.assertRaisesRegex(ValueError, "a=int"):
                cg.check_json("a=int", data)
        with self.assertRaises(ValueError):
            cg.check_json("a=str", rb'{"a":"\ud800"}')

    def test_retry(self):
        s = bridge.Session(self.path, "Dev", "work")
        s.call(
            "update",
            {
                "op": "new",
                "task": "B",
                "goal": "bill",
                "note": "amount",
                "json_fields": "yuan=int",
            },
        )
        args = {"task": "B", "base": "v1", "note": "ok"}
        self.assertEqual(
            s.call("update", dict(args, op="claim", epoch=0))["json_fields"], "yuan=int"
        )
        tip = cg.read()[1]
        for bad in ['{"total":70}', '{"yuan":"70"}']:
            with self.assertRaisesRegex(ValueError, "yuan=int"):
                s.call("update", dict(args, op="submit", epoch=1, content=bad))
            self.assertEqual(cg.read()[1], tip)
        s.call("update", dict(args, op="submit", epoch=1, content='{"yuan":70}'))
        peer = bridge.Session(self.path, "Peer", "review")
        page = peer.call("inspect", {"task": "B", "epoch": 1})
        result = peer.call(
            "review",
            {
                "task": "B",
                "epoch": 1,
                "revision": page["revision"],
                "op": "accept",
                "note": "ok",
            },
        )
        self.assertEqual(result["status"], "done")

    def test_old_candidate(self):
        self.call(
            "new",
            "B",
            "--goal",
            "cost",
            "--by",
            "Lead",
            "--note",
            "price",
            "--json-fields",
            "yuan=int",
        )
        self.call(
            "claim",
            "B",
            "--epoch",
            "0",
            "--by",
            "Dev",
            "--base",
            "v1",
            "--note",
            "start",
        )
        _, tip, events = cg.read()
        args = ["B", "--epoch", "1", "--base", "v1", "--note", "ok"]
        self.call("submit", *args, "--by", "Dev", "--evidence", "external", fail=True)
        self.assertEqual(cg.read()[1], tip)
        bad = b'{"total":70}'
        digest = cg.fingerprint(bad)
        old = dict(events[-1], action="submit", status="review", evidence=digest)
        rev = cg.save(False, tip, events + [old], bad)
        review = [*args, "--by", "Peer", "--evidence", digest, "--checked"]
        self.call("accept", *review, fail=True)
        self.assertEqual(cg.read()[1], rev)
        from datetime import datetime, timezone
        from types import SimpleNamespace

        import receive

        _, _, prior = cg.read()
        decision = cg.change(
            cg.project(prior),
            SimpleNamespace(
                id="B",
                action="accept",
                epoch=1,
                by="Peer",
                note="ok",
                base="v1",
                evidence=digest,
                checked=True,
            ),
            datetime.now(timezone.utc),
        )
        receipt = cg.save(False, rev, prior + [decision])
        self.git("update-ref", cg.REF, rev, receipt)
        with self.assertRaisesRegex(ValueError, "yuan=int"):
            receive.receive(self.path, receipt, "B", "Peer", True)
        self.assertEqual(cg.read()[1], rev)
        self.call("return", *review)
        self.assertEqual(cg.project(cg.read()[2])["B"]["json_fields"], "yuan=int")
