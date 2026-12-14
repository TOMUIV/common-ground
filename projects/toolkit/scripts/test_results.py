import os
import unittest
from datetime import datetime
from unittest.mock import patch

import cg
import results
import test_cg


class Results(unittest.TestCase):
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
        self.out = self.path / "results.html"

    def page(self, ref):
        results.export(self.out, ["B=" + ref])
        return self.out.read_text(encoding="utf8")

    def accept(self, ref):
        self.call(
            "accept",
            "B",
            "--by",
            "Review",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--checked",
            "--note",
            "hidden-note",
            "--evidence",
            ref,
        )

    def test_withdrawal(self):
        self.new("A")
        self.finish("A")
        self.new("B", "A")
        self.act("claim", "B", 0)
        src = self.path / "source"
        src.write_bytes(b"report<article>\n</pre><script>payload-4182</script>")
        ref = cg.fingerprint(src.read_bytes())
        self.call(
            "submit",
            "B",
            "--by",
            "Dev",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--note",
            "hidden-note",
            "--file",
            src,
        )
        self.assertNotIn("payload-4182", self.page(ref))
        self.accept(ref)
        doc = self.page(ref)
        self.assertIn("report&lt;article&gt;", doc)
        self.assertNotIn("<script>", doc)
        self.assertNotIn("hidden-note", doc)
        self.new("Unrelated")
        self.act("note", "B", 1)
        with patch.object(results.os, "replace") as replace:
            self.assertEqual(doc, self.page(ref))
            replace.assert_not_called()
        self.call("ask", "B", "--epoch", "1", "--by", "Dev", "--note", "direct hold")
        held = self.page(ref)
        self.assertNotIn("payload-4182", held)
        self.assertNotIn(ref, held)
        self.assertIn("暂不可引用", held)
        self.call(
            "resolve",
            "B",
            "--epoch",
            "1",
            "--by",
            "Lead",
            "--checked",
            "--question",
            "direct hold",
            "--note",
            "keep version",
        )
        self.assertIn("payload-4182", self.page(ref))
        self.assertNotIn("payload-4182", self.page("sha256:" + "a" * 64))
        self.page(ref)
        self.call(
            "ask", "A", "--epoch", "1", "--by", "Dev", "--note", "private-question"
        )
        doc = self.page(ref)
        for token in ["payload-4182", ref, "private-question"]:
            self.assertNotIn(token, doc)
        self.assertIn("暂不可引用", doc)

    def test_commit_and_preservation(self):
        self.git("commit", "--allow-empty", "-qm", "feature summary")
        ref = self.git("rev-parse", "HEAD")
        self.new("B")
        self.act("claim", "B", 0)
        self.call(
            "submit",
            "B",
            "--by",
            "Dev",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--note",
            "private",
            "--evidence",
            ref,
        )
        self.accept(ref)
        self.assertIn("feature summary", self.page(ref))
        self.assertIn("导出时的顶端提交", self.page(ref))
        with patch.object(results.os, "replace") as replace:
            self.page(ref)
            replace.assert_not_called()
        old = self.out.read_bytes()
        with (
            patch.object(results, "head", side_effect=[ref, "b" * 40]),
            self.assertRaises(ValueError),
        ):
            self.page(ref)
        self.assertEqual(self.out.read_bytes(), old)
        self.out.write_bytes(old + b"edit")
        with self.assertRaises(ValueError):
            self.page(ref)
        self.assertEqual(self.out.read_bytes(), old + b"edit")

    def test_branch_policy(self):
        self.git("commit", "--allow-empty", "-qm", "approved-summary")
        ref = self.git("rev-parse", "HEAD")
        self.git("branch", "release", ref)
        self.new("B")
        self.act("claim", "B", 0)
        self.call(
            "submit",
            "B",
            "--by",
            "Dev",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--note",
            "private",
            "--evidence",
            ref,
        )
        self.accept(ref)

        def publish(name):
            results.export(self.out, ["B=" + ref], branch=name, require_tip=True)
            return self.out.read_text(encoding="utf8")

        self.assertIn("approved-summary", publish("main"))
        self.git("commit", "--allow-empty", "-qm", "later")
        self.assertIn("历史提交", self.page(ref))
        for name in ("main", "missing"):
            doc = publish(name)
            self.assertIn("已隐藏", doc)
            self.assertNotIn(ref, doc)
            self.assertNotIn("approved-summary", doc)
        self.assertIn("approved-summary", publish("release"))
        old = self.out.read_bytes()
        for bad in (None, "main^", "..", "coordination"):
            with self.assertRaises(ValueError):
                publish(bad)
        with (
            patch.object(results, "branch_head", side_effect=[ref, "f" * 40]),
            self.assertRaises(ValueError),
        ):
            publish("release")
        self.assertEqual(self.out.read_bytes(), old)

    def test_decision_order(self):
        entry = {"id": "B", "epoch": 1, "evidence": "r1", "time": "same"}

        def current(*events):
            return results.current_submissions({"B": entry}, events)

        submit = dict(entry, action="submit")
        resolve = dict(entry, action="resolve")
        accept = dict(entry, action="accept")
        self.assertEqual(current(accept), set())
        self.assertEqual(current(submit, resolve, accept), set())
        for op in ("return", "reopen", "withdraw", "handoff", "ask"):
            self.assertEqual(current(submit, dict(entry, action=op), accept), set(), op)
        self.assertEqual(current(submit, accept, dict(entry, action="note")), {"B"})
        self.assertEqual(current(resolve, submit, accept), {"B"})
        self.assertEqual(current(dict(submit, epoch=0), accept), set())
        self.assertEqual(current(dict(submit, evidence="wrong"), accept), set())
        self.assertEqual(current(submit, dict(resolve, epoch=0), accept), {"B"})

    def test_return_reopen_and_resubmit(self):
        self.new("B")
        src = self.path / "data"
        src.write_bytes(b"proof-only")
        ref = cg.fingerprint(src.read_bytes())

        def show(visible):
            results.export(self.out, ["B=" + ref], require_current=True)
            text = self.out.read_text(encoding="utf8")
            for token in (ref, "proof-only"):
                self.assertEqual(token in text, visible)

        for n in (1, 2, 3):
            self.act("claim", "B", n - 1)
            show(False)
            self.call(
                "submit",
                "B",
                "--by",
                "Dev",
                "--epoch",
                str(n),
                "--base",
                "v1",
                "--note",
                "ok",
                "--file",
                src,
            )
            show(False)

            def review(op):
                self.call(
                    op,
                    "B",
                    "--by",
                    "Reviewer",
                    "--epoch",
                    str(n),
                    "--base",
                    "v1",
                    "--checked",
                    "--note",
                    "checked",
                    "--evidence",
                    ref,
                )

            if n == 1:
                review("return")
                show(False)
                continue
            review("accept")
            show(True)
            if n == 2:
                review("reopen")
                show(False)

    def test_current_export(self):
        self.new("A")
        self.finish("A")
        self.new("B", "A")
        self.act("claim", "B", 0)
        src = self.path / "proof"
        src.write_bytes(b"private-old-data")
        ref = cg.fingerprint(src.read_bytes())
        self.call(
            "submit",
            "B",
            "--by",
            "Dev",
            "--epoch",
            "1",
            "--base",
            "v1",
            "--note",
            "ok",
            "--file",
            src,
        )
        self.accept(ref)

        def strict():
            results.export(self.out, ["B=" + ref], require_current=True)
            return self.out.read_text(encoding="utf8")

        self.assertIn("private-old-data", strict())
        self.act("ask", "A", 1)
        self.assertNotIn("private-old-data", strict())
        self.call(
            "resolve",
            "A",
            "--by",
            "Lead",
            "--epoch",
            "1",
            "--checked",
            "--question",
            "确认",
            "--note",
            "private-answer",
        )
        self.assertIn("private-old-data", self.page(ref))
        page = strict()
        self.assertIn("有后续裁决", page)
        for data in ("private-old-data", "private-answer", ref):
            self.assertNotIn(data, page)

    def test_transitive(self):
        ref = "a" * 40
        board = {
            "A": {"evidence": ref},
            "B": {"needs": ["A"], "evidence": "sha256:" + "b" * 64},
            "C": {"needs": ["B"], "evidence": "sha256:" + "c" * 64},
        }
        self.assertTrue(results.matches_tip(board, "C", ref, "f" * 40))
        self.assertFalse(results.matches_tip(board, "C", ref, ref))
        board["A"]["evidence"] = "ticket-123"
        self.assertFalse(results.matches_tip(board, "C", ref, "f" * 40))
        board["A"]["evidence"] = "sha256:" + "1" * 64
        self.assertTrue(results.matches_tip(board, "C", "", "f" * 40))
        board["A"]["evidence"] = ref
        for revision in ("", "d" * 40, "f" * 40):
            self.assertFalse(results.matches_tip(board, "C", revision, "f" * 40))

    def test_partial_and_replaced(self):
        self.git("commit", "--allow-empty", "-qm", "visible title")
        good = self.git("rev-parse", "HEAD")
        separate = self.git("commit-tree", "HEAD^{tree}", "-m", "disconnected")
        self.new("B")
        self.finish("B")
        _, tip, events = cg.read()
        # Synthetic accepted records against real Git objects and missing blobs.
        selected = {
            "ok": good,
            "away": separate,
            "missing": "f" * len(good),
            "blob": "sha256:" + "a" * 64,
        }
        fixtures = [
            events[-1] | {"id": k, "epoch": "<img>", "evidence": v}
            for k, v in selected.items()
        ]
        doc = results.render(
            selected, tip, fixtures, datetime.now().astimezone(), good
        ).decode()
        self.assertEqual(doc.count("内容未核实"), 3)
        self.assertIn("visible title", doc)
        self.assertIn("&lt;img&gt;", doc)
        self.assertNotIn("<img>", doc)
        fixtures.append(fixtures[0] | {"epoch": 2, "evidence": separate})
        doc = results.render(
            selected, tip, fixtures, datetime.now().astimezone(), good
        ).decode()
        self.assertIn("版本已变", doc)
        self.assertNotIn("visible title", doc)

    def test_bad_pins(self):
        item = "A=" + "a" * 40
        for items in [[], ["A=main"], [item, item], ["X=<tag>"]]:
            with self.assertRaises(ValueError):
                results.pins(items)
