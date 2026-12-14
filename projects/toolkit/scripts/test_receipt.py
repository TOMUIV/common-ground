import os
import unittest
from unittest.mock import patch

import bridge
import cg
import receipt
import test_cg


class Receipt(unittest.TestCase):
    call = test_cg.Cli.call
    git = test_cg.Cli.git
    new = test_cg.Cli.new
    act = test_cg.Cli.act
    finish = test_cg.Cli.finish

    def setUp(self):
        test_cg.Cli.setUp(self)
        for guard in (
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ):
            guard.start()
            self.addCleanup(guard.stop)
        self.new("Raw")
        self.finish("Raw")
        self.new("Summary", "Raw")
        self.prior = self.git("rev-parse", "coordination")

    def status(self, who="Dev", since=None):
        return receipt.verify(self.path, "Summary", who, since or self.prior)["result"]

    def test_file(self):
        self.assertEqual(self.status(), "missing")
        self.act("claim", "Summary", 0)
        self.assertEqual(self.status(), "missing")
        s = bridge.Session(self.path, "Dev", "work")
        args = dict(task="Summary", epoch=1)
        s.call(
            "update", dict(**args, op="submit", note="见附件", base="v1", content="23")
        )
        second = self.git("rev-parse", "coordination")
        self.assertEqual(self.status(), "submitted")
        self.assertEqual(self.status("Other"), "missing")
        self.assertEqual(self.status(since=second), "missing")
        with self.assertRaises(ValueError):
            self.status(since="a" * 40)
        self.assertEqual(second, self.git("rev-parse", "coordination"))
        r = bridge.Session(self.path, "Peer", "review")
        doc = r.call("inspect", args)
        r.call("review", dict(**args, op="accept", note="ok", revision=doc["revision"]))
        self.assertEqual(self.status(), "accepted")
        self.act("ask", "Raw", 1, "Lead")
        self.assertEqual(self.status(), "held")

    def test_stale(self):
        self.act("claim", "Summary", 0)
        self.act("submit", "Summary", 1)
        self.assertEqual(self.status(), "external")
        self.act("return", "Summary", 1, "Peer")
        self.assertEqual(self.status(), "superseded")
        self.act("claim", "Summary", 1, "Other")
        self.assertEqual(self.status(), "superseded")


if __name__ == "__main__":
    unittest.main()
