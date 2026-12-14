"""Pinned source-to-target messages, independent of result validity."""

import json
import os
import unittest
from unittest.mock import patch

import cg
import team
import test_dependency_release


class Notices(unittest.TestCase):
    fixture = test_dependency_release.Release
    call = fixture.call
    new = fixture.new
    act = fixture.act
    git = fixture.git
    finish = fixture.finish

    def setUp(self):
        self.fixture.setUp(self)
        for handle in (
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ):
            handle.start()
            self.addCleanup(handle.stop)
        self.new("Input")
        self.finish("Input")
        self.new("B", "Input")
        self.finish("B")

    def test_local_dependency_still_blocks_without_cross_group_notice(self):
        self.call("new", "Local", "--goal", "Input/check", "--needs", "Input",
                  "--by", "Lead", "--note", "verify")
        self.act("claim", "Local", 0)
        self.act("reopen", "Input", 1, "Reviewer")
        events = cg.read()[2]
        board = cg.project(events)
        self.assertEqual(cg.blockers(board, board["Local"]), ["Input"])
        self.assertEqual(list(team.notices(events, "Input")), [])
        self.assertEqual([n["target"] for n in team.notices(events)], ["B"])
        start = json.loads(self.call("layout", "start", "--by", "Dev"))
        self.assertNotIn("Input", start["teamUpdates"])

    def test_diamond(self):
        self.new("C", "Input")
        self.finish("C")
        self.call(
            "new",
            "Report",
            "--by",
            "Lead",
            "--goal",
            "Report/one",
            "--note",
            "check",
            "--needs",
            "B",
            "C",
        )
        self.act("claim", "Report", 0)
        self.assertFalse(list(team.notices(cg.read()[2])))
        self.act("reopen", "Input", 1, "Reviewer")
        notices = json.loads(self.call("team", "--group", "Report"))["groups"]["Report"]
        self.assertEqual(len(notices), 1)
        notice = notices[0]
        self.assertEqual(notice["source"], "Input")
        self.assertEqual(notice["blocked"], ["Input"])
        self.assertEqual(
            json.loads(self.call("layout", "start", "--by", "Dev"))["teamUpdates"][
                "Report"
            ],
            [["Input", "Report"]],
        )
        with self.assertRaises(ValueError):
            team.acknowledge(cg.read(), notice["receipt"], "Other", "checked")
        self.call(
            "team", "--ack", notice["receipt"], "--by", "Dev", "--note", "图表等待重算"
        )
        self.assertEqual(list(team.notices(cg.read()[2], "Report")), [])
        self.assertEqual(
            cg.blockers(cg.project(cg.read()[2]), cg.project(cg.read()[2])["Report"]),
            ["Input"],
        )
        with self.assertRaises(ValueError):
            team.acknowledge(cg.read(), notice["receipt"], "Dev", "duplicate")
        self.finish("Input", 1)
        updated = list(team.notices(cg.read()[2], "Report"))
        self.assertEqual(len(updated), 1)
        self.assertNotEqual(updated[0]["receipt"], notice["receipt"])
        self.assertEqual(updated[0]["blocked"], ["Input"])

    def test_replaced(self):
        self.call("ask", "Input", "--by", "Lin", "--epoch", "1", "--note", "same?")
        snapshot = cg.read()
        (row,) = team.notices(snapshot[2])
        self.assertEqual(row["change"], "same?")
        self.call(
            "resolve",
            "Input",
            "--epoch",
            "1",
            "--by",
            "Lin",
            "--question",
            "same?",
            "--checked",
            "--note",
            "confirmed",
        )
        newtip = self.git("rev-parse", "coordination")
        with self.assertRaises(ValueError):
            team.acknowledge(cg.read(), row["receipt"], "Dev", "old")
        (row,) = team.notices(cg.read()[2])
        self.assertEqual(row["change"], "confirmed")
        self.assertEqual(self.git("rev-parse", "coordination"), newtip)
