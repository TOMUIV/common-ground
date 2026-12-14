import json
import unittest

import bridge
import test_git_input


class Sets(unittest.TestCase):
    base_case = test_git_input.GitInput
    call = base_case.call
    git = base_case.git
    new = base_case.new
    approve = base_case.approve

    def commit(self, data):
        (self.path / "rules").write_bytes(b"x" * 17000)
        (self.path / "extra").write_bytes(b"outside")
        (self.path / "big").write_bytes(b"x" * 50000)
        self.git("add", "rules", "extra", "big")
        return self.base_case.commit(self, data)

    def test_sets(self):
        self.base_case.setUp(self)
        self.approve()

        def session(*paths, work=False):
            return bridge.Session(
                self.path,
                "Writer" if work else "Audit",
                "work" if work else "review",
                input_files=[("A", "1", self.head, p) for p in paths],
            )

        with self.assertRaisesRegex(ValueError, "Combined"):
            session("big", "rules").call("inspect", self.key)
        s = session("file", "rules", work=True)
        claim = {
            "op": "claim",
            "task": "B",
            "base": "bill",
            "epoch": 0,
            "note": "start",
        }
        s.call("update", claim)
        submit = dict(claim, op="submit", epoch=1, content="result")
        first = s.call("inspect", self.key)
        with self.assertRaisesRegex(ValueError, "inspect A"):
            s.call("update", submit)
        last = s.call("inspect", dict(self.key, offset=first["nextOffset"]))
        self.assertEqual(
            json.loads(first["content"] + last["content"]),
            {"file": "变更\n", "rules": "x" * 17000},
        )
        s.call("update", submit)
        for paths in [("file",), ("file", "rules", "extra"), ("rules", "file")]:
            r = session(*paths)
            candidate = r.call("inspect", {"task": "B", "epoch": 1})
            accept = {
                "op": "accept",
                "task": "B",
                "epoch": 1,
                "note": "ok",
                "revision": candidate["revision"],
            }
            page = r.call("inspect", self.key)
            while page["nextOffset"] is not None:
                page = r.call("inspect", dict(self.key, offset=page["nextOffset"]))
            if len(paths) != 2:
                with self.assertRaisesRegex(ValueError, "selection mismatch"):
                    r.call("review", accept)
            else:
                self.assertEqual(r.call("review", accept)["status"], "done")

    def test_invalid(self):
        pin = ("A", "1", "a" * 40, "file")
        for other in [pin, ("A", "2", pin[2], "rules"), ("A", "1", "b" * 40, "rules")]:
            with self.assertRaises(ValueError):
                bridge.file_pins([pin, other])
        with self.assertRaises(ValueError):
            bridge.file_pins([(*pin[:3], str(i)) for i in range(9)])

    def test_legacy_resubmit(self):
        from datetime import datetime, timezone
        from types import SimpleNamespace
        import cg

        t = datetime.now(timezone.utc)
        for action, status in (("return", "review"), ("reopen", "done")):
            item = {
                "id": "B",
                "owner": "Dev",
                "status": status,
                "base": "old",
                "epoch": 1,
                "evidence": "candidate",
                "inputSets": {"A": "old-set"},
            }
            a = SimpleNamespace(
                id="B",
                action=action,
                by="Peer",
                note="retry",
                checked=True,
                base="old",
                epoch=1,
                evidence="candidate",
            )
            opened = cg.change({"B": item}, a, t)
            self.assertNotIn("inputSets", opened)
            # Legacy writers copy unknown fields on claim and submit.
            legacy = {
                **opened,
                "epoch": 2,
                "status": "active",
                "owner": "Dev",
                "evidence": "",
            }
            self.assertNotIn(
                "inputSets", {**legacy, "status": "review", "evidence": "new"}
            )
            legacy.update(
                inputSets=item["inputSets"],
                expires=cg.stamp(t.replace(year=t.year + 1, day=1)),
                check=cg.stamp(t),
            )
            a = SimpleNamespace(
                id="B",
                action="submit",
                by="Dev",
                note="again",
                base="old",
                epoch=2,
                evidence="new",
            )
            self.assertNotIn("inputSets", cg.change({"B": legacy}, a, t))
