"""End-to-end Git receipts for the offline decision desk."""

import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import cg
import decide
import test_cg
from demo import sample


class Decisions(unittest.TestCase):
    git = test_cg.Cli.git
    call = test_cg.Cli.call

    def setUp(self):
        test_cg.Cli.setUp(self)
        for ctx in [
            patch.dict(os.environ, self.env, clear=True),
            patch.object(cg, "ROOT", self.path),
        ]:
            ctx.start()
            self.addCleanup(ctx.stop)
        es = sample()
        self.tip = cg.save(False, cg.read()[1], es)
        board = cg.project(es)
        self.data = dict(
            schema="cg.decisions/1",
            tip=self.tip,
            answers=[
                dict(
                    task=k,
                    epoch=1,
                    question=board[k]["question"]["text"],
                    answer="确认保留原规则",
                    mode=op,
                )
                for k, op in [("MAP", "resolve"), ("API", "note")]
            ],
        )
        self.file = self.path / "答复.json"
        self.dump()

    def dump(self):
        self.file.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf8")

    def run_packet(self, key=None):
        return decide.decide(self.path, self.file, "Lead", key)

    def test_delivery(self):
        preview = self.run_packet()
        self.assertEqual(cg.read()[1], self.tip)
        self.run_packet(preview)
        _, tip, es = cg.read()
        self.assertEqual(self.git("rev-parse", tip + "^"), self.tip)
        self.assertEqual([e["action"] for e in es[-2:]], ["resolve", "note"])
        board = cg.project(es)
        self.assertTrue(
            cg.view(board, board["VIEW"], datetime.now(timezone.utc))["usable"]
        )
        self.assertIn("question", board["API"])
        for who, op in [("Bo", "resolve"), ("Kai", "note")]:
            rows = cg.inbox(es, board, who, datetime.now(timezone.utc), len(es) - 2)
            self.assertEqual(rows[0]["recent"][0]["op"], op)
        with self.assertRaises(ValueError):
            self.run_packet(preview)
        self.assertEqual(cg.read()[1], tip)

    def test_tip_is_only_checkpoint(self):
        self.data["source"] = "f" * len(self.tip)
        self.dump()
        with self.assertRaisesRegex(ValueError, "格式错误"):
            self.run_packet()
        del self.data["source"]
        self.data["tip"] = "invalid"
        self.dump()
        with self.assertRaisesRegex(ValueError, "完整协调提交号"):
            self.run_packet()
        self.assertEqual(cg.read()[1], self.tip)

    def test_changed_input(self):
        self.call("note", "DATA", "--epoch", "1", "--by", "An", "--note", "核查目录")
        with self.assertRaises(ValueError):
            self.run_packet()
        self.assertIn("question", cg.project(cg.read()[2])["MAP"])

    def test_repeated_question(self):
        row = self.data["answers"][0]
        self.call(
            "resolve",
            "MAP",
            "--epoch",
            "1",
            "--question",
            row["question"],
            "--by",
            "Lead",
            "--checked",
            "--note",
            "旧问题",
        )
        self.call("ask", "MAP", "--epoch", "1", "--by", "Bo", "--note", row["question"])
        with self.assertRaises(ValueError):
            self.run_packet()

    def test_preview_binding(self):
        token = self.run_packet()
        self.call("note", "DOC", "--epoch", "1", "--by", "An", "--note", "无关更新")
        with self.assertRaises(ValueError):
            self.run_packet(token)
        token = self.run_packet()
        with self.assertRaises(ValueError):
            decide.decide(self.path, self.file, "Other", token)
        self.data["answers"][1]["answer"] = "有修改"
        self.dump()
        with self.assertRaises(ValueError):
            self.run_packet(token)
        self.run_packet(self.run_packet())

    def test_remote_race(self):
        remote = str(self.path.parent / "shared.git")
        self.git("init", "-q", "--bare", remote)
        self.git("remote", "add", "origin", remote)
        self.git("push", "origin", "coordination")
        token = self.run_packet()
        save = cg.save

        def concurrent(*args):
            self.call("note", "DOC", "--epoch", "1", "--by", "An", "--note", "新证据")
            return save(*args)

        with (
            patch.object(cg, "save", concurrent),
            self.assertRaises(cg.PublicationError),
        ):
            self.run_packet(token)
        remote_on, tip, es = cg.read()
        self.assertTrue(remote_on)
        self.assertEqual(es[-1]["message"], "新证据")
        self.assertIn("question", cg.project(es)["MAP"])
        self.run_packet(self.run_packet())
        _, final, es = cg.read()
        self.assertEqual(self.git("rev-parse", final + "^"), tip)
        self.assertEqual([e["action"] for e in es[-2:]], ["resolve", "note"])

    def test_reject(self):
        self.data["answers"].append(self.data["answers"][0])
        self.dump()
        with self.assertRaises(ValueError):
            self.run_packet()
        self.file.write_text('{"tip":"a","tip":"b"}', encoding="utf8")
        with self.assertRaises(ValueError):
            self.run_packet()
        self.assertEqual(self.tip, cg.read()[1])


if __name__ == "__main__":
    unittest.main()
