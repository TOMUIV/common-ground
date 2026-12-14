import unittest
from datetime import datetime, timezone
import briefing
import cg


class Summary(unittest.TestCase):
    def test_work(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def task(n, **kw):
            item = dict(
                id=n,
                goal=n + "/x",
                base="v",
                status="active",
                owner="Lin",
                blocked=[],
                check="2027-01-01T00:00:00Z",
                expires="2028-01-01T00:00:00Z",
            )
            item.update(kw)
            return item

        rows = [
            task("a"),
            task("b", check=now.isoformat()),
            task("c", owner="M", question={"text": "?"}),
            task("d", owner="K", expires=now.isoformat()),
            task("e", owner="Q", status="open"),
            task("f", status="done", verifyCurrent=True),
            task("g", status="done"),
            task("h", blocked=["a"], owner="Z", base="v2"),
        ]
        s = briefing.summarize(rows, now, [("a", "h", "h")])
        self.assertEqual(s["counts"], dict(working=0, check=1, waiting=2, expired=1))
        self.assertEqual(s["holding"],3)
        mixed = briefing.summarize([task("x"),task("y",expires=now.isoformat())],now)
        self.assertEqual(mixed["holding"],1)
        self.assertEqual(mixed["counts"]["expired"],1)
        self.assertEqual(s["risks"], ["b", "d", "f", "h"])
        self.assertEqual(s["ready"], ["g"])
        self.assertEqual(s["decisions"], ["c"])
        self.assertEqual(s["overlaps"], [["a", "b", "c", "d", "e"]])
        p = briefing.page(dict(tip="v", time="now", tasks=rows, briefing=s), "h")
        self.assertIn(dict(source="a", target="h"), p["items"])
        self.assertEqual(p["items"][0]["owner"], "Z")

    def test_no_leak(self):
        events = [
            dict(id=n, goal=n + "/x", status="open", action="new", note=n, needs=[],epoch=0)
            for n in ("a", "b")
        ]
        self.assertNotIn("briefing", cg.board_data("v", events, False, "a"))
        self.assertIn("briefing", cg.board_data("v", events, False))
