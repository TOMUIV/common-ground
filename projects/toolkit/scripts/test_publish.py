"""Real local Git with fault injection at the final ref update."""

import os
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cg
import test_cg


class Publish(unittest.TestCase):
    git = test_cg.Cli.git
    call = test_cg.Cli.call
    new = test_cg.Cli.new
    act = test_cg.Cli.act
    finish = test_cg.Cli.finish

    def setUp(self):
        test_cg.Cli.setUp(self)
        for p in [
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ]:
            p.start()
            self.addCleanup(p.stop)
        self.new("A")
        self.args = SimpleNamespace(
            id="A", action="note", by="Lin", epoch=0, note="start"
        )

    def test_lost_receipt(self):
        git = cg.git
        calls = []

        def interrupt(*a, **kw):
            answer = git(*a, **kw)
            if a[0] == "update-ref":
                calls.append(a[2])
                raise subprocess.TimeoutExpired("git", 30)
            return answer

        with patch.object(cg, "git", interrupt):
            rev, event = cg.publish(cg.read(), self.args)
        _, tip, events = cg.read()
        self.assertEqual([tip], calls)
        self.assertEqual(rev, tip)
        self.assertEqual(len(events), 2)
        self.assertEqual(event, events[-1])

    def expired_chain(self):
        self.finish("A")
        self.new("B", "A")
        self.finish("B")
        self.new("C", "B")
        self.act("claim", "C", 0)
        # Seed an expired lease in the isolated fixture, without changing system time.
        _, tip, events = cg.read()
        events[-1]["expires"] = "2020-01-01T00:00:00+00:00"
        cg.save(False, tip, events)

    def test_take_race(self):
        self.expired_chain()
        save = cg.save
        for target in ("C", "A", None):
            snap = cg.read()
            args = SimpleNamespace(
                id="C",
                action="take",
                by="East",
                epoch=1,
                checked=True,
                check=15,
                ttl=45,
                base="v1",
                note="verified",
                since=snap[1],
            )
            calls = []

            def race(*params, task=target, attempts=calls):
                attempts.append(params[1])
                if len(attempts) == 1:
                    self.act("note", task or "D", 1 if task else 0, "Lee")
                return save(*params)

            if not target:
                self.new("D")
                snap = cg.read()
                args.since = snap[1]
            with patch.object(cg, "save", race):
                if target:
                    with self.assertRaisesRegex(ValueError, "新记录"):
                        cg.publish(snap, args)
                else:
                    cg.publish(snap, args)
            events = cg.read()[2]
            self.assertEqual(len(calls), 1 if target else 2)
            self.assertEqual(events[-1]["action"], "note" if target else "take")
            self.assertEqual(cg.project(events)["C"]["epoch"], 1 if target else 2)

    def test_take_checkpoint(self):
        self.expired_chain()
        take = "take C --by East --epoch 1 --base v1 --note checked --checked".split()
        seen = cg.read()[1]
        self.call("note", "C", "--by", "Dev", "--epoch", "1", "--note", "job running")
        self.call(*take, fail=True)
        self.call(*take, "--since", seen, fail=True)
        seen = cg.read()[1]
        self.act("note", "A", 1)
        self.call(*take, "--since", seen, fail=True)
        current = cg.read()[1]
        self.call(*take, "--since", current[:9], fail=True)
        self.assertEqual(cg.read()[1], current)
        self.new("D")
        self.call(*take, "--since", current)
        self.assertEqual(cg.read()[2][-1]["epoch"], 2)

    def test_no_change_no_retry(self):
        git = cg.git
        calls = []

        def fail(*a, **kw):
            if a[0] == "update-ref":
                calls.append(1)
                raise ValueError("write denied")
            return git(*a, **kw)

        with patch.object(cg, "git", fail), self.assertRaises(cg.PublicationError):
            cg.publish(cg.read(), self.args)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(cg.read()[2]), 1)

    def test_unrelated_then_same(self):
        snap = cg.read()
        self.new("B")
        cg.publish(snap, self.args)
        snap = cg.read()
        self.act("note", "A", 0, "Lee")
        with self.assertRaisesRegex(ValueError, "新记录"):
            cg.publish(snap, self.args)
        self.assertEqual([e["author"] for e in cg.read()[2][-2:]], ["Lin", "Lee"])

    def test_dependency_note(self):
        self.finish("A")
        self.new("B", "A")
        self.finish("B")
        self.new("C", "B")
        self.args.id = "C"
        snap = cg.read()
        self.act("note", "A", 1, "Lee")
        with self.assertRaisesRegex(ValueError, "新记录"):
            cg.publish(snap, self.args)

    def test_duplicate_goal(self):
        snap = cg.read()
        self.new("B")
        self.args.action = "new"
        self.args.id = "Other"
        self.args.goal = "Ｂ"
        with self.assertRaisesRegex(ValueError, "重复"):
            cg.publish(snap, self.args)

    def test_endpoint(self):
        self.git("remote", "add", "origin", "../hub")
        self.git("remote", "set-url", "--push", "origin", "../other")
        with self.assertRaisesRegex(ValueError, "读写一致"):
            cg.endpoint()

    def test_required_version(self):
        self.call(
            "new",
            "B",
            "--goal",
            "result",
            "--by",
            "Dev",
            "--note",
            "test",
            "--required-base",
            "v1",
        )
        self.call(
            "claim",
            "B",
            "--by",
            "Dev",
            "--base",
            "v2",
            "--epoch",
            "0",
            "--note",
            "test",
            fail=True,
        )
        self.act("claim", "B", 0)
        self.act("handoff", "B", 1)
        self.call(
            "claim",
            "B",
            "--by",
            "Dev",
            "--base",
            "v2",
            "--epoch",
            "1",
            "--note",
            "test",
            fail=True,
        )
        self.act("claim", "B", 1)


if __name__ == "__main__":
    unittest.main()
