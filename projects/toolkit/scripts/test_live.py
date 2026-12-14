"""Run directly for a disposable, local browser integration check."""

import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import portable


@contextmanager
def serve(bundle, repo):
    proc = subprocess.Popen(
        [sys.executable, "-I", "-X", "utf8", bundle, "desk", "--repo", repo],
        stdout=subprocess.PIPE,
        encoding="utf8",
    )
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        yield url
    finally:
        proc.terminate()
        proc.wait(10)
        proc.stdout.close()


def check(root):
    from playwright.sync_api import sync_playwright

    bundle = root / "cg.pyz"
    portable.build(bundle)
    repo = root / "demo"
    subprocess.run(
        [sys.executable, Path(__file__).with_name("demo.py"), repo],
        check=True,
        timeout=30,
    )

    def change(name):
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                bundle,
                "new",
                name,
                "--goal",
                name + "/test",
                "--note",
                "check",
                "--by",
                "Dev",
                "--repo",
                repo,
            ],
            check=True,
            timeout=20,
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.set_default_timeout(8500)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((repo / "board.html").as_uri())
        assert page.locator("#liveDesk").is_hidden()
        with serve(bundle, repo) as url:
            assert page.request.get(url + "unknown").status == 404
            assert (
                page.request.get(
                    url + "tip", headers={"Sec-Fetch-Site": "cross-site"}
                ).status
                == 403
            )
            assert page.request.post(url).status == 501
            page.goto(url)
            page.wait_for_function(
                "document.querySelector('#connection').textContent.includes('刚核对')"
            )
            change("AUTO")
            page.locator("#checkNow").click()
            page.locator("summary code", has_text="AUTO").wait_for()
            page.locator(
                "details", has=page.locator("summary code", has_text="MAP")
            ).locator("summary").click()
            field = page.locator("textarea:visible").first
            field.fill("保留原有口径")
            change("LATER")
            page.locator("#checkNow").click()
            page.locator("#fresh").wait_for()
            assert field.input_value() == "保留原有口径"
            assert not page.locator("summary code", has_text="LATER").count()
            with page.expect_popup() as new:
                page.locator("#fresh").click()
            new.value.locator("summary code", has_text="LATER").wait_for()
            new.value.close()
            assert field.input_value() == "保留原有口径"
        page.locator("#checkNow").click()
        page.wait_for_function(
            "document.querySelector('#connection').textContent.includes('连接中断')"
        )
        assert field.input_value() == "保留原有口径"
        assert not errors, errors
        browser.close()
    print("PASS offline, live refresh, draft preservation, new tab and disconnect")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
