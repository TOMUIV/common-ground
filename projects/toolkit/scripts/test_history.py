"""Verify every decoded field, deletion, epoch and boundary against the input records."""

import json
import random
import unittest

from bridge import history_page


def restore(page):
    if "encoding" not in page:
        return page["history"]
    event = {}
    out = []
    for row in page["history"]:
        for k in row.get("drop", []):
            del event[k]
        event.update(row["set"])
        out.append(dict(event))
    return out


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


class History(unittest.TestCase):
    def test_boundaries(self):
        rng = random.Random(19)
        events = []
        for i in range(401):
            row = dict(
                action=rng.choice(["ask", "resolve", "note", "progress"]),
                time=i,
                epoch=i // 39,
                author="An",
                note="记录" + str(i),
                brief="按当前口径复核出行成本和人数。" * 20,
            )
            if i % 7:
                row["decision"] = {
                    "answer": rng.choice([True, False, 1, 0, 0.0, None, "待定"])
                }
            if i % 3:
                row["pins"] = {"Upstream": i // 91}
            if i % 5:
                row["question"] = {"text": "价格？", "by": "Lin"}
            if row["action"] == "note":
                row["message"] = "\n这是一条留言"
            events.append(row)
        events.reverse()
        before = canonical(events)
        for start in range(len(events) + 1):
            batch = events[start : start + 20]
            full = history_page(batch, False)
            short = history_page(batch, True)
            self.assertEqual(canonical(restore(short)), canonical(batch))
            self.assertEqual(full, dict(history=batch))
            self.assertLessEqual(len(canonical(short)), len(canonical(full)))
        self.assertEqual(before, canonical(events))

    def test_short(self):
        for batch in [
            [],
            [dict(action="new")],
            [dict(action="new"), dict(action="claim")],
        ]:
            self.assertEqual(history_page(batch, True), dict(history=batch))


if __name__ == "__main__":
    unittest.main()
