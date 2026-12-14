"""Exercise long-lived read sessions in disposable real repositories."""

import os
import unittest
from unittest.mock import patch

import bridge
import cg
import review_queue
import test_cg


class Runtime(unittest.TestCase):
    call = test_cg.Cli.call
    git = test_cg.Cli.git
    new = test_cg.Cli.new

    def setUp(self):
        test_cg.Cli.setUp(self)
        for ctx in [
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ]:
            ctx.start()
            self.addCleanup(ctx.stop)
        self.new("A")

    def test_unicode(self):
        before = cg.read()[1]
        text = "第一行\u2028第二行\u2029末段\u0085结束\n换行"
        self.call("note", "A", "--by", "X", "--epoch", "0", "--note", text)
        _, tip, events = cg.read()
        self.assertEqual(events[-1]["message"], text)
        self.assertEqual(cg.checkpoint(tip, events, before), 1)
        self.assertEqual(review_queue.queue(self.path, tip)["items"], [])
        self.new("B")
        _, next_tip, events = cg.read()
        self.assertEqual(cg.checkpoint(next_tip, events, tip), 2)
        self.assertEqual(events[1]["message"], text)

    def test_legacy_unicode(self):
        import json
        import subprocess

        _, tip, events = cg.read()
        events[0]["note"] = "prev\u2028next\u2029\u0085"

        def blob(*args, data):
            return (
                subprocess.check_output(
                    ["git", "-C", self.path, *args], input=data, timeout=15
                )
                .decode()
                .strip()
            )

        raw = (json.dumps(events[0], ensure_ascii=False) + "\n").encode()
        oid = blob("hash-object", "-w", "--stdin", data=raw)
        tree = blob("mktree", data=f"100644 blob {oid}\tevents.jsonl\n".encode())
        legacy = self.git("commit-tree", tree, "-p", tip, "-m", "legacy")
        self.git("update-ref", cg.REF, legacy, tip)
        self.assertEqual(cg.read()[2], events)
        self.new("B")
        self.assertEqual(
            len(self.git("show", "coordination:events.jsonl").splitlines()), 2
        )
        self.assertEqual(cg.read()[2][0], events[0])

    def test_cache_refresh(self):
        s = bridge.Session(self.path, "Lin")
        with patch.object(cg, "load_events", wraps=cg.load_events) as load:
            d = s.call("board", dict(task="A"))
            d["history"][0]["note"] = "mutated"
            d["tasks"][0]["needs"].append("missing")
            s.call("inbox", {})
            reread = s.call("board", dict(task="A"))
            self.assertEqual(load.call_count, 1)
            self.assertNotEqual(reread["history"][0]["note"], "mutated")
            self.assertEqual(reread["tasks"][0]["needs"], [])
            self.new("B")
            self.assertEqual(len(s.call("board", {})["tasks"]), 2)
            self.assertEqual(load.call_count, 2)

    def test_remote_offline(self):
        hub = self.path.parent / "hub"
        self.git("init", "--bare", "-q", hub)
        self.git("remote", "add", "origin", hub)
        self.git("push", "-q", "origin", "coordination")
        session = bridge.Session(self.path, "Lin", origin=True)
        session.call("board", {})
        hub.rename(hub.with_name("offline"))
        with self.assertRaises(ValueError):
            session.call("board", {})
        self.assertEqual(len(session.snapshot[1]), 1)


if __name__ == "__main__":
    unittest.main()
