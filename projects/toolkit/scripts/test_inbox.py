import json
import unittest
from datetime import datetime, timedelta

import cg
import test_cg


class Inbox(unittest.TestCase):
    setUp = test_cg.Cli.setUp
    git = test_cg.Cli.git
    call = test_cg.Cli.call
    act = test_cg.Cli.act
    new = test_cg.Cli.new
    finish = test_cg.Cli.finish

    def items(self, who, since):
        return json.loads(self.call("inbox", "--by", who, "--since", since, "--json"))[
            "items"
        ]

    def test_checkpoint(self):
        self.new("Input")
        self.finish("Input")
        self.new("Result", "Input")
        self.finish("Result")
        tip = self.git("rev-parse", "coordination")
        self.assertEqual(self.items("Dev", tip), [])
        self.act("note", "Result", 1, "Lin")
        self.assertEqual(self.items("Dev", tip)[0]["changes"], 1)
        second = self.git("rev-parse", "coordination")
        self.assertEqual(self.items("Dev", second), [])
        self.act("reopen", "Input", 1, "Reviewer")
        newtip = self.git("rev-parse", "coordination")
        self.assertEqual(self.items("Reviewer", newtip)[0]["reasons"], ["hold-release"])
        self.assertEqual(self.items("Dev", newtip)[0]["reasons"], ["rework"])
        self.assertEqual(self.items("Other", tip), [])
        self.call("inbox", "--by", "Dev", "--since", "f" * 40, fail=True)
        self.call("inbox", "--by", "Dev", "--since", "--all", fail=True)
        self.assertEqual(newtip, self.git("rev-parse", "coordination"))

    def test_takeover_and_time(self):
        self.new("A")
        self.act("claim", "A", 0)
        events = [
            json.loads(line)
            for line in self.git("show", "coordination:events.jsonl").splitlines()
        ]
        t = datetime.fromisoformat(events[-1]["time"])
        for minutes, expected in ((14, []), (15, ["check"]), (45, ["expired"])):
            rows = cg.inbox(
                events,
                cg.project(events),
                "Dev",
                t + timedelta(minutes=minutes),
                len(events),
            )
            self.assertEqual([r for row in rows for r in row["reasons"]], expected)
        self.act("handoff", "A", 1)
        tip = self.git("rev-parse", "coordination")
        self.act("claim", "A", 1, "Lee")
        self.assertEqual(self.items("Dev", tip)[0]["role"], "former-owner")
        self.assertEqual(self.items("Lee", tip), [])

    def test_downstream_resume(self):
        self.new("Raw")
        self.finish("Raw")
        self.new("Mid", "Raw")
        self.finish("Mid")
        self.new("Stats", "Mid")
        self.act("claim", "Stats", 0, "Lin")
        before = self.git("rev-parse", "coordination")
        self.act("ask", "Raw", 1, "Yan")
        paused = self.git("rev-parse", "coordination")
        self.assertEqual(self.items("Lin", paused)[0]["reasons"], ["pause"])
        self.call(
            "resolve",
            "Raw",
            "--epoch",
            "1",
            "--by",
            "Lead",
            "--note",
            "不变",
            "--checked",
            "--question",
            "确认",
        )
        (row,) = self.items("Lin", paused)
        (gap,) = self.items("Lin", before)
        self.assertEqual(gap["reasons"], ["upstream-decision"])
        self.assertEqual(gap["upstreamDecisions"], row["upstreamDecisions"])
        self.assertEqual(gap["upstreamDecisions"][0]["answer"], "不变")
        self.assertEqual(
            (row["task"], row["reasons"], row["needs"]), ("Stats", ["resumed"], ["Mid"])
        )
        fresh = json.loads(self.call("inbox", "--by", "Lin", "--json"))
        self.assertEqual(fresh["items"][0]["reasons"], ["active"])
        self.assertEqual(self.items("Lin", fresh["tip"]), [])
        self.act("reopen", "Raw", 1, "Reviewer")
        self.finish("Raw", 1)
        self.assertEqual(self.items("Lin", paused)[0]["reasons"], ["pause"])

    def test_diamond(self):
        now = datetime.now().astimezone()

        def done(key, needs=()):
            return dict(
                id=key,
                goal=key,
                epoch=1,
                status="done",
                action="accept",
                author="QA",
                owner="Dev",
                needs=list(needs),
                pins={n: 1 for n in needs},
                base="v",
                note="ok",
            )

        def resolve(key, text):
            return dict(
                done(key),
                action="resolve",
                author="Lead",
                decision=dict(answer=text, by="Yan"),
                time=cg.stamp(now),
            )

        task = done("C", ["A", "B"])
        events = [
            done("Raw"),
            done("Other"),
            done("A", ["Raw"]),
            done("B", ["Raw"]),
            dict(task, action="claim", status="active"),
            task,
        ]
        start = len(events)
        events.extend(
            [
                resolve("Raw", "first"),
                resolve("Other", "PRIVATE"),
                resolve("Raw", "x" * 210),
            ]
        )
        for who in ("Dev", "QA"):
            rows = cg.inbox(events, cg.project(events), who, now, start)
            row = next(r for r in rows if r["task"] == "C")
            self.assertNotIn("PRIVATE", str(row))
            (decision,) = row["upstreamDecisions"]
            self.assertEqual(
                (
                    decision["task"],
                    decision["count"],
                    decision["answer"],
                    decision["truncated"],
                ),
                ("Raw", 2, "x" * 200, True),
            )
        self.assertEqual(
            cg.inbox(events, cg.project(events), "Stranger", now, start), []
        )
        self.assertEqual(
            cg.inbox(events, cg.project(events), "QA", now, len(events)), []
        )
        events.extend([dict(task, action="take", epoch=2), dict(task, epoch=2)])
        self.assertFalse(
            any(
                r["task"] == "C"
                for r in cg.inbox(events, cg.project(events), "QA", now, start)
                if r.get("upstreamDecisions")
            )
        )

    def test_multiple_decisions(self):
        self.new("A")
        tip = self.git("rev-parse", "coordination")
        for name in ["Lin", "Yan"]:
            self.act("ask", "A", 0, name)
            self.call(
                "resolve",
                "A",
                "--epoch",
                "0",
                "--by",
                "Owner",
                "--note",
                name + "答复",
                "--question",
                "确认",
                "--checked",
            )
        self.assertEqual(self.items("Lin", tip)[0]["recent"][0]["text"], "Lin答复")
        self.assertEqual(self.items("Yan", tip)[0]["recent"][0]["text"], "Yan答复")


if __name__ == "__main__":
    unittest.main()
