"""Receiver checks against synthetic local Git histories."""

import json
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

import authority
import cg
import guard
import portable
import test_authority
import test_decide


class Range(unittest.TestCase):
    setUp = test_decide.Decisions.setUp
    git = test_decide.Decisions.git
    call = test_decide.Decisions.call
    dump = test_decide.Decisions.dump

    def validate(self, rev):
        return guard.check_range(self.tip, rev, b"{}")

    def test_note_and_ask(self):
        self.call("note", "DOC", "--epoch", "1", "--by", "Lin", "--note", "普通留言")
        self.call("ask", "DOC", "--epoch", "1", "--by", "Lin", "--note", "确认范围")
        self.assertEqual(self.validate(cg.read()[1])["commits"], 2)
        self.assertEqual(self.validate(self.tip)["commits"], 0)
        with self.assertRaises(ValueError):
            self.validate("0" * len(self.tip))

    def test_withdraw(self):
        before = cg.project(cg.load_events(self.tip))
        prior = before["DOC"]
        row = {
            **prior,
            "status": "open",
            "action": "withdraw",
            "author": prior["owner"],
            "note": "recheck",
        }
        row.pop("inputSets", None)
        guard.ordinary(before.copy(), [row])
        for key, wrong in (("author", "Other"), ("evidence", "mismatched")):
            with self.assertRaisesRegex(ValueError, "无效撤回"):
                guard.ordinary(before.copy(), [dict(row, **{key: wrong})])

    def test_altered_history(self):
        _, tip, events = cg.read()
        self.call("note", "DOC", "--epoch", "1", "--by", "Lin", "--note", "追加")
        _, later, rows = cg.read()
        rows[0]["note"] = "changed"
        rows.append(rows[-1])
        changed = cg.save(False, later, rows)
        with self.assertRaisesRegex(ValueError, "历史被改写"):
            self.validate(changed)
        with self.assertRaises(ValueError):
            guard.check_range(changed, tip, b"{}")
        self.assertEqual(cg.read()[1], changed)

    def test_merge(self):
        self.call("note", "DOC", "--epoch", "1", "--by", "Lin", "--note", "追加")
        _, later, events = cg.read()
        merged = cg.save(False, later, events + [events[-1]], receipt=self.tip)
        with self.assertRaisesRegex(ValueError, "单父"):
            self.validate(merged)

    def test_pending(self):
        _, tip, events = cg.read()
        item = cg.project(events)["MAP"]
        for changed in (
            dict(item, action="progress", question=None),
            dict(item, action="note", decision={"answer": "wrong"}),
            dict(item, action="new"),
            dict(item, action="unknown"),
            dict(item, action="ask"),
        ):
            with self.assertRaises(ValueError):
                guard.ordinary({"MAP": item}, [changed])
        changed = dict(item, action="accept")
        del changed["question"]
        rev = cg.save(False, tip, events + [changed])
        with self.assertRaisesRegex(ValueError, "待决问题"):
            self.validate(rev)

    def test_unproved_resolution(self):
        _, tip, events = cg.read()
        board = cg.project(events)
        args = SimpleNamespace(
            action="resolve",
            id="MAP",
            by="Lead",
            checked=True,
            epoch=1,
            question=board["MAP"]["question"]["text"],
            note="未签",
        )
        event = cg.change(board, args, datetime.now(timezone.utc))
        rev = cg.save(False, tip, events + [event])
        with self.assertRaisesRegex(ValueError, "缺少唯一"):
            self.validate(rev)
        self.assertEqual(cg.read()[1], rev)


class SignedBatch(unittest.TestCase):
    setUp = test_authority.Signed.setUp
    git = test_authority.Signed.git
    call = test_authority.Signed.call
    dump = test_authority.Signed.dump
    write_policy = test_authority.Signed.write_policy
    sign = test_authority.Signed.sign
    execute = test_authority.Signed.execute

    def test_checked_snapshot(self):
        app = self.path.parent / "app.pyz"
        dest = self.path.parent / "board.html"
        portable.build(app)

        def export(end, error=None):
            cmd = [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                app,
                "guard",
                "--repo",
                self.path,
                "--since",
                self.tip,
                "--until",
                end,
                "--policy",
                self.policy,
                "--html",
                dest,
            ]
            run = subprocess.run(
                cmd, capture_output=True, timeout=60, check=False, encoding="utf8"
            )
            if error:
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(error, run.stderr)
                return
            self.assertEqual(run.returncode, 0, run.stderr)
            page = dest.read_text(encoding="utf8")
            data = json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])
            self.assertEqual(data["tip"], end)
            self.assertEqual(data["decisionCheck"], json.loads(run.stdout))
            return data

        signed = self.execute(embed=True, apply=self.execute(embed=True))
        self.call(
            "ask", "DOC", "--by", "Lin", "--epoch", "1", "--note", "later-question"
        )
        self.call(
            "resolve",
            "DOC",
            "--by",
            "Someone",
            "--epoch",
            "1",
            "--question",
            "later-question",
            "--checked",
            "--note",
            "unsigned-answer",
        )
        latest = cg.read()[1]
        self.assertEqual(export(self.tip)["decisionCheck"]["resolutions"], 0)
        data = export(signed)
        self.assertEqual(data["decisionCheck"]["resolutions"], 1)
        self.assertEqual(data["history"], cg.load_events(signed))
        self.assertNotIn("later-question", dest.read_text(encoding="utf8"))
        saved = dest.read_bytes()
        export(latest, "缺少唯一")
        self.assertEqual(dest.read_bytes(), saved)
        self.rules["members"]["Lead"]["tasks"] = ["API"]
        self.write_policy()
        export(signed, "未授权")
        self.assertEqual(dest.read_bytes(), saved)

    def test_blank_questions_and_decisions(self):
        for extra in ([], ["--note", "   "]):
            self.call("ask", "DOC", "--by", "Lin", "--epoch", "1", *extra, fail=True)
            self.call(
                "resolve",
                "MAP",
                "--by",
                "Lead",
                "--epoch",
                "1",
                "--checked",
                "--question",
                self.data["answers"][0]["question"],
                *extra,
                fail=True,
            )
            self.assertEqual(cg.read()[1], self.tip)

    def test_decision_and_offline_receipt(self):
        initial = cg.load_events(self.tip)
        event = cg.change(
            cg.project(initial),
            SimpleNamespace(
                id="DOC",
                action="accept",
                epoch=1,
                by="Peer",
                base="v2",
                evidence="demo-DOC",
                checked=True,
                note="checked",
            ),
            datetime.now(timezone.utc),
        )
        data = "".join(json.dumps(row) + "\n" for row in initial + [event]).encode()
        blob = cg.git("hash-object", "-w", "--stdin", data=data)
        tree = cg.git("mktree", data=f"100644 blob {blob}\tevents.jsonl\n".encode())
        side = self.git("commit-tree", tree, "-p", self.tip, "-m", "DOC accept")
        current = self.execute(embed=True, apply=self.execute(embed=True))
        end = cg.save(False, current, cg.load_events(current) + [event], receipt=side)
        verified = guard.check_range(
            self.tip, end, self.policy.read_bytes(), allow_receipts=True
        )
        self.assertEqual(
            verified,
            dict(
                start=self.tip, end=end, commits=2, signed=1, resolutions=1, receipts=1
            ),
        )
        self.rules["members"]["Lead"]["tasks"] = ["API"]
        self.write_policy()
        with self.assertRaisesRegex(ValueError, "未授权"):
            guard.check_range(
                self.tip, end, self.policy.read_bytes(), allow_receipts=True
            )

    def test_exact_signed_batch(self):
        real = self.execute(embed=True, apply=self.execute(embed=True))
        policy = self.policy.read_bytes()
        result = guard.check_range(self.tip, real, policy)
        self.assertEqual((result["signed"], result["resolutions"]), (1, 1))
        proof = authority.envelope(*authority.embedded(real))
        events = cg.load_events(real)
        resolve, note = events[-2:]
        self.assertEqual([resolve["action"], note["action"]], ["resolve", "note"])

        def reject(rows, reason):
            data = "".join(json.dumps(row) + "\n" for row in rows).encode()
            blob = cg.git("hash-object", "-w", "--stdin", data=data)
            tree = cg.git("mktree", data=f"100644 blob {blob}\tevents.jsonl\n".encode())
            candidate = self.git(
                "commit-tree", tree, "-p", self.tip, "-m", "batch", "-m", proof
            )
            self.assertEqual(authority.embedded(candidate), authority.embedded(real))
            with self.assertRaisesRegex(ValueError, reason):
                guard.check_range(self.tip, candidate, policy)

        for action in ("accept", "note", "ask"):
            with self.subTest(extra=action):
                reject(events + [dict(note, action=action)], "记录条数不匹配")
        for action in ("accept", "ask"):
            with self.subTest(replace=action):
                reject(
                    events[:-1] + [dict(note, action=action)], "实际记录与授权答复不符"
                )
        reject(events[:-1] + [dict(note, question=None)], "实际记录与授权答复不符")
        altered = dict(resolve, decision=dict(resolve["decision"], answer="改写"))
        reject(events[:-2] + [altered, note], "实际记录与授权答复不符")
        self.assertEqual(cg.read()[1], real)


if __name__ == "__main__":
    unittest.main()
