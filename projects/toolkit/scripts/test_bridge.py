"""Exercise the adapter as a stdio client against disposable local Git."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_cg


class Client(unittest.TestCase):
    setUp = test_cg.Cli.setUp
    git = test_cg.Cli.git
    call = test_cg.Cli.call

    def rpc(self, actor, mode, *calls, limit=32, claims=None):
        commands = [
            ("initialize", dict(protocolVersion="2025-06-18")),
            ("tools/list", {}),
        ]
        commands.extend(
            ("tools/call", dict(name=name, arguments=params)) for name, params in calls
        )
        lines = [
            json.dumps(dict(id=i, jsonrpc="2.0", method=k, params=v))
            for i, (k, v) in enumerate(commands)
        ]
        lines.insert(
            1, json.dumps(dict(jsonrpc="2.0", method="notifications/initialized"))
        )
        proc = subprocess.run(
            [
                sys.executable,
                Path(__file__).with_name("bridge.py"),
                "--repo",
                self.path,
                "--actor",
                actor,
                "--budget",
                str(limit),
                *(["--claim-limit", str(claims)] if claims is not None else []),
                *(["--mode", mode] if mode else []),
            ],
            env=self.env,
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
            timeout=40,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in rows], list(range(len(commands))))
        self.assertEqual(rows[0]["result"]["protocolVersion"], "2025-06-18")
        results = [r["result"] for r in rows[2:]]
        return [t["name"] for t in rows[1]["result"]["tools"]], [
            None if r["isError"] else json.loads(r["content"][0]["text"])
            for r in results
        ]

    def test_roles(self):
        new = ("update", dict(op="new", task="A", goal="demo", note="原始要求"))
        tools, r = self.rpc("X", None, new, ("board", {}), ("board", {}), limit=2)
        self.assertEqual(tools, ["inbox", "board", "inspect"])
        _, items = self.rpc("X", None, ("inbox", {}), ("inbox", {"actor": "Y"}))
        self.assertEqual(items[0]["items"], [])
        self.assertIsNone(items[1])
        self.assertEqual(r[1]["tasks"], [])
        self.assertIsNone(r[0])
        self.assertIsNone(r[2])
        claim = dict(op="claim", task="A", epoch=0, base="v", note="领")
        submit = dict(
            op="submit", task="A", epoch=1, base="v", note="交", content="hello"
        )
        _, r = self.rpc(
            "X",
            "work",
            new,
            ("update", dict(claim, actor="Y")),
            ("update", claim),
            ("update", submit),
            ("board", {}),
        )
        self.assertIsNone(r[1])
        self.assertEqual(r[4]["tasks"][0]["brief"], "原始要求")
        self.assertIn("historyHint", r[4])
        self.assertNotIn("history", r[4])
        _, history = self.rpc("Z", None, ("board", dict(task="A")))
        self.assertEqual(
            [e["action"] for e in history[0]["history"]], ["submit", "claim", "new"]
        )
        inspect = ("inspect", dict(task="A", epoch=1))
        review = dict(
            task="A", op="accept", epoch=1, revision="2cf24dba5fb0", note="verified"
        )
        _, r = self.rpc("x", "both", inspect, ("review", review))
        self.assertEqual(r[0]["content"], "hello")
        self.assertIsNone(r[1])
        _, r = self.rpc(
            "Y",
            "review",
            ("review", review),
            ("inspect", dict(task="A", epoch=0)),
            inspect,
            ("review", dict(review, revision="0")),
            ("review", review),
        )
        self.assertEqual(r[:2], [None, None])
        self.assertIsNone(r[3])
        self.assertEqual(r[4]["status"], "done")

    def test_claim_limit(self):
        def new(key):
            return ("update", dict(op="new", task=key, goal=key, note="demo"))

        def claim(key, epoch):
            return (
                "update",
                dict(op="claim", task=key, epoch=epoch, base="v", note="start"),
            )

        _, r = self.rpc(
            "X",
            "work",
            new("A"),
            new("B"),
            claim("A", 1),
            claim("A", 0),
            claim("B", 0),
            (
                "update",
                dict(
                    op="submit",
                    task="A",
                    epoch=1,
                    base="v",
                    note="ready",
                    content="hello",
                ),
            ),
            claims=1,
        )
        self.assertIsNone(r[2])
        self.assertEqual(r[3]["claimsLeft"], 0)
        self.assertIsNone(r[4])
        self.assertEqual(r[5]["status"], "review")
        _, second = self.rpc("Y", "work", claim("B", 0), claims=1)
        self.assertEqual(second[0]["owner"], "Y")

    def test_decision_changed(self):
        from unittest.mock import patch

        import bridge

        with patch.dict("os.environ", self.env, clear=True):
            session = bridge.Session(self.path, "Y", "review")
            args = ["A", "--by", "X", "--note", "info"]
            self.call("new", *args, "--goal", "demo")
            self.call("claim", *args, "--epoch", "0", "--base", "v")
            path = self.path / "example"
            path.write_bytes(b"hello")
            self.call("submit", *args, "--epoch", "1", "--base", "v", "--file", path)
            key = dict(task="A", epoch=1)
            data = session.call("inspect", key)
            review = dict(**key, revision=data["revision"], op="accept", note="ok")
            self.call("ask", *args, "--epoch", "1")
            self.call(
                "resolve",
                "A",
                "--by",
                "Z",
                "--epoch",
                "1",
                "--question",
                "info",
                "--note",
                "new rule",
                "--checked",
            )
            with self.assertRaisesRegex(ValueError, "Inspect"):
                session.call("review", review)
            self.assertEqual(
                session.call("inspect", key)["decision"]["answer"], "new rule"
            )
            self.assertEqual(session.call("review", review)["status"], "done")

    def test_interleaved_files(self):
        from unittest.mock import patch

        import bridge

        with patch.dict("os.environ", self.env, clear=True):
            w = bridge.Session(self.path, "Author", "work")
            r = bridge.Session(self.path, "Reader", "review")
            bodies = {"A": "中文" * 6000, "B": "🌲" * 7000}
            for key, body in bodies.items():
                w.call("update", dict(op="new", task=key, goal=key, note="file"))
                w.call(
                    "update",
                    dict(op="claim", task=key, epoch=0, base="v1", note="start"),
                )
                w.call(
                    "update",
                    dict(
                        op="submit",
                        task=key,
                        epoch=1,
                        base="v1",
                        note="ok",
                        content=body,
                    ),
                )

            def read(key, offset=0):
                return r.call("inspect", dict(task=key, epoch=1, offset=offset))

            a, b = read("A"), read("B")
            self.assertTrue(a["nextOffset"] and b["nextOffset"])
            with self.assertRaises(ValueError):
                r.call(
                    "review",
                    dict(
                        task="A",
                        epoch=1,
                        revision=a["revision"],
                        op="accept",
                        note="early",
                    ),
                )
            w.call("update", dict(op="note", task="A", epoch=1, note="changed"))
            with self.assertRaises(ValueError):
                read("A", a["nextOffset"])
            for key, page in (("B", b), ("A", read("A"))):
                body = page["content"]
                while page["nextOffset"]:
                    page = read(key, page["nextOffset"])
                    body += page["content"]
                self.assertEqual(body, bodies[key])
                self.assertIn(key, r.seen)

    def test_paging(self):
        from unittest.mock import patch

        import bridge

        with patch.dict("os.environ", self.env, clear=True):
            self.call("new", "A", "--goal", "demo", "--by", "T", "--note", "target")
            session = bridge.Session(self.path, "Lin", compact=True)
            for name, params in [
                ("board", {}),
                ("board", {"task": "A"}),
                ("inbox", {}),
            ]:
                session.call(name, params)
            self.call("note", "A", "--epoch", "0", "--by", "T", "--note", "change")
            for name, params in [
                ("board", {}),
                ("board", {"task": "A"}),
                ("inbox", {}),
            ]:
                with self.assertRaisesRegex(ValueError, "offset 0"):
                    session.call(name, dict(params, offset=1))
                session.call(name, params)
                session.call(name, dict(params, offset=1))
            from datetime import datetime, timedelta, timezone

            self.call(
                "claim",
                "A",
                "--by",
                "Lin",
                "--base",
                "v1",
                "--epoch",
                "0",
                "--note",
                "start",
            )
            query = {"since": session.call("board", {})["tip"]}
            work = bridge.Session(self.path, "Lin", "work")
            self.assertEqual(work.call("inbox", {})["items"][0]["task"], "A")
            with self.assertRaisesRegex(ValueError, "Missing base"):
                work.call(
                    "update",
                    dict(op="submit", task="A", epoch=1, note="ready", content="file"),
                )
            with self.assertRaisesRegex(ValueError, "board"):
                work.call("inspect", dict(task="A", epoch=1))
            self.assertEqual(work.call("board", {})["tip"], query["since"])
            fresh = session.call("inbox", query)
            self.assertEqual(fresh["items"], [])
            with patch.object(bridge, "datetime") as clock:
                clock.now.return_value = datetime.now(timezone.utc) + timedelta(
                    minutes=46
                )
                with self.assertRaisesRegex(ValueError, "offset 0"):
                    session.call("inbox", dict(query, offset=1))
                expired = session.call("inbox", query)
                self.assertEqual(expired["tip"], fresh["tip"])
                self.assertIn("expired", expired["items"][0]["reasons"])

    def test_remote(self):
        self.git("remote", "add", "origin", "../local")
        with self.assertRaisesRegex(AssertionError, "Remote access"):
            self.rpc("X", None)

    def test_required_base(self):
        new = (
            "update",
            dict(op="new", task="A", goal="output", note="test", required_base="v1"),
        )
        claim = dict(op="claim", task="A", note="start", base="v1")
        _, r = self.rpc(
            "X",
            "work",
            new,
            ("update", claim),
            ("update", dict(claim, epoch=0, base="wrong")),
            ("update", dict(claim, epoch=0)),
        )
        self.assertEqual(r[0]["required_base"], "v1")
        self.assertEqual(r[1:3], [None, None])
        self.assertEqual((r[3]["epoch"], r[3]["base"]), (1, "v1"))


if __name__ == "__main__":
    unittest.main()
