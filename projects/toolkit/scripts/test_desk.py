"""Optional Edge test of real offline downloads and Git publication."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def run(root):
    repo = root / "校园协作示例"

    def cli(name, *args):
        return subprocess.check_output(
            [
                sys.executable,
                "-X",
                "utf8",
                Path(__file__).with_name(name + ".py"),
                *args,
            ],
            encoding="utf8",
            timeout=30,
        )

    cli("demo", repo)
    snapshot = repo / "board.html"
    bundle = root / "答复.json"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(offline=True)
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(snapshot.as_uri())

        def choose(text):
            page.locator("#filters button").filter(has_text=text).click()
            return set(page.locator("summary code").all_text_contents())

        assert choose("可引用成果") == {"DATA"}
        assert choose("待决策") == {"MAP", "API"}
        for key, answer in [
            ("MAP", "保留原图。"),
            ("API", "请查 </script><script>throw 1</script> 的显示。"),
        ]:
            row = page.locator("details").filter(
                has=page.locator("summary code", has_text=key)
            )
            row.locator("summary").click()
            row.locator("textarea").fill(answer)
            select = row.locator(".fields select")
            assert select.input_value() == "note"
            if key == "MAP":
                select.select_option("resolve")
                page.locator("#search").fill("API")
        assert "MAP" in page.locator("#pending").inner_text()
        for w in (360, 768, 1280):
            page.set_viewport_size({"width": w, "height": 840})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.locator("#clear").click()
        with page.expect_download() as dl:
            page.locator("#download").click()
        dl.value.save_as(bundle)
        packet = json.loads(bundle.read_bytes())
        assert {e["task"]: e["mode"] for e in packet["answers"]} == {
            "MAP": "resolve",
            "API": "note",
        }
        args = ("decide", bundle, "--by", "Lead", "--repo", repo)
        token = cli(*args).split()[-1]
        assert (
            subprocess.check_output(
                ["git", "-C", repo, "rev-parse", "coordination"], text=True
            ).strip()
            == packet["tip"]
        )
        assert "已写入 2 条" in cli(*args, "--apply", token)
        cli("cg", "board", "--repo", repo, "--html", snapshot)
        page.reload()
        assert choose("可引用成果") == {"DATA"}
        assert choose("已验收待核对") == {"MAP", "VIEW"}
        assert choose("待决策") == {"API"}
        page.locator("summary").click()
        assert not errors, errors
        browser.close()
    print(
        "PASS offline Edge, 3 widths, 2 replies, 1 remaining question, 1 ready and 2 to verify"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
