"""Offline browser checks. Optional Playwright and local Chromium."""

import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from overview import export
from playwright.sync_api import sync_playwright


def check(page, width):
    page.set_viewport_size({"width": width, "height": 850})
    assert page.locator("body").evaluate("e=>e.scrollWidth<=innerWidth")
    assert page.locator("#list details").count() > 0
    first = page.locator("#list summary").first
    first.click()
    assert page.locator("details[open] li").count() > 0
    page.locator("#search").fill("none-shall-match-123456789")
    assert page.locator("details").count() == 0
    page.locator("#clear").click()
    page.locator("#group").select_option(index=1)
    assert page.locator("details").count() > 0
    page.locator("#clear").click()


def test(browser, provided):
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "board.html"
        dest.write_text("manual notes")
        try:
            export(dest, {})
        except ValueError:
            pass
        else:
            raise AssertionError("overwrote a manual file")
        assert dest.read_text() == "manual notes"
        now = datetime.now(timezone.utc)
        demo = dict(
            id="T",
            status="active",
            author="Lin",
            owner="Lin",
            action="claim",
            goal="模块/校验",
            note="</script><img src=x onerror=alert(1)>",
            epoch=1,
            time=now.isoformat(),
            check=(now + timedelta(seconds=3)).isoformat(),
            expires=(now + timedelta(seconds=30)).isoformat(),
            blocked=[],
        )
        f = Path(tmp) / "snap.html"
        data = dict(
            name="Test",
            time=now.isoformat(),
            tip="abc",
            remote=False,
            tasks=[demo],
            history=[demo],
        )
        export(f, data)
        export(f, data)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.clock.install(time=now)
        page.goto(f.as_uri())
        assert "未核验裁决签名" in page.locator("#trust").inner_text()
        assert page.locator("img").count() == 0
        assert page.locator("summary span").inner_text() == "进行中"
        assert "在领成员 1" in page.locator(".pane strong").first.inner_text().replace("  ", " ")
        page.locator(".pane button").first.click()
        assert "Lin" in page.locator("#count").inner_text()
        page.locator("#clear").click()
        page.clock.fast_forward(16000)
        assert page.locator("summary span").inner_text() == "待确认"
        page.clock.fast_forward(32000)
        assert page.locator("summary span").inner_text() == "核查接管"
        assert "已到期" in page.locator(".pane button").first.inner_text()
        page.locator("#metrics button").nth(1).click()
        assert page.locator("details").count() == 1
        held = dict(demo, id="B", blocked=["T"], status="open", owner="")
        blocked = Path(tmp) / "held.html"
        export(blocked, dict(data, tasks=[demo, held], history=[demo, held],
            briefing={"groups":{"g":{"incoming":[["T","B"]]}},"overlaps":[["B","T"]]}))
        page.goto(blocked.as_uri())
        page.locator("#routing button").first.click()
        assert "T → B" in page.locator("#routing").inner_text()
        page.locator(".pane").last.locator("button").first.click()
        assert page.locator("#group").input_value()=="模块"
        page.locator("#clear").click()
        page.get_by_role("button", name="依赖受阻 1", exact=True).click()
        assert page.locator("details").count() == 1
        assert page.locator("summary span").inner_text() == "依赖受阻"
        page.locator("summary").click()
        assert "先复核 T" in page.locator("details").inner_text()
        late = dict(demo,id="late",expires=now.isoformat())
        work = dict(demo,id="work",check=(now+timedelta(days=1)).isoformat(),
                    expires=(now+timedelta(days=2)).isoformat())
        mixed = Path(tmp) / "mixed.html"
        export(mixed,dict(data,tasks=[work,late],history=[work,late]))
        page.goto(mixed.as_uri())
        assert "在领成员 1" in page.locator(".pane strong").first.inner_text().replace("  ", " ")
        assert "已到期" in page.locator(".pane button").first.inner_text()
        assert page.locator(".pane").first.locator("button").count()==1
        checked = Path(tmp) / "checked.html"
        proof = dict(start="a"*40, end="b"*40, resolutions=1)
        export(checked, dict(data, tip=proof["end"], decisionCheck=proof))
        for width in (360, 768, 1280):
            page.set_viewport_size({"width":width,"height":850})
            page.goto(checked.as_uri())
            trust = page.locator("#trust").inner_text()
            assert "已验签并核对授权的裁决 1 条" in trust
            assert "不含起点" in trust
            assert page.locator("body").evaluate("e=>e.scrollWidth<=innerWidth")
            page.goto(Path(provided).resolve().as_uri())
            check(page, width)
        assert not errors, errors
        page.close()
        print("PASS blocked filter, details, escaping, time, file preservation and 3 widths")


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        test(b, sys.argv[1])
        b.close()
