# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the one-file UI with an offline, intercepted document response."""

import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]


def test_ui():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"),
            args=["--disable-dev-shm-usage"],
        )
        errors = []
        for width, height in ((1400, 900), (390, 844), (320, 800)):
            page = browser.new_page(
                viewport=dict(width=width, height=height), offline=True, accept_downloads=True
            )
            page.set_default_timeout(12000)
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on(
                "request",
                lambda r: None
                if r.url == "http://localhost/"
                else errors.append("outgoing request " + r.url),
            )
            page.route(
                "http://localhost/",
                lambda route: route.fulfill(
                    path=root / "Kernel-Lens.html", content_type="text/html"
                ),
            )
            page.goto("http://localhost/")
            page.wait_for_selector("#response h2")

            def ask(text):
                page.fill("#question", text)
                page.press("#question", "Enter")
                return page.inner_text("#response")

            def fitted():
                assert page.evaluate("document.body.scrollWidth<=window.innerWidth"), width

            fitted()
            assert "sort_one_run" in page.inner_text("#response") and "367" in page.inner_text(
                "#caption"
            )
            assert "1,495" in page.inner_text("#identity")
            with page.expect_download() as whole:
                page.click("#save")
            assert whole.value.path().read_bytes() == (root / "src/targeted.c").read_bytes()
            page.click("#diff")
            assert "sort_one_run" in page.inner_text("#pane")
            with page.expect_download() as dl:
                page.click("#save")
            assert (
                dl.value.path().read_bytes() == (root / "patches/targeted.patch").read_bytes()
            )
            assert "2,548" in ask("How do you choose?")
            assert "578" in ask("What about file sizes?")
            assert "ordinary" in ask("Route 8050")
            assert "1,507" in ask("Was boot faster?")
            assert "4,096" in ask("How fast on 4,096 ordered keys?")
            assert "random" in ask("What about random?").lower()
            assert "256" in ask("What about 256?")
            page.click("#prev")
            assert "4,096" in page.inner_text("#response")
            page.click("#next")
            assert "256" in page.inner_text("#response")
            assert "init/main.c:" in ask("Where is start_kernel?")
            with page.expect_download() as main:
                page.click("#save")
            assert b"start_kernel(void)" in main.value.path().read_bytes()
            assert "sort_r" in ask("Show source for sort_one_run")
            assert "31.07" in ask("fresh 7302")
            assert "90.63" in ask("audit 3353")
            assert "0.91" in ask("what did it learn?")
            assert "No matching" not in ask("What regressed?")
            assert "test guest" in ask("Can I install this?")
            assert "boot or application" in ask("How fast is the kernel?")
            assert "could not match" in ask("what is a xxyyzztt?")
            fitted()
            page.click("#tryTab")
            assert "6,145" in page.inner_text("#forecast")
            page.select_option("#pattern", "custom")
            page.fill("#keys", "1, 2")
            page.click("#run")
            assert "32" in page.inner_text("#forecast")
            page.fill("#keys", ", ".join(str(i) for i in range(32)))
            page.click("#run")
            assert "156" in page.inner_text("#forecast")
            fitted()
            page.click("#findTab")
            page.fill("#find", "schedule")
            page.locator("#hits button").first.click()
            assert "kernel/sched/core.c" in page.inner_text("#filetitle")
            fitted()
            page.set_input_files("#file", root / "bin/original/sort.o")
            expect(page.locator("#identity")).to_contain_text("matched sort.o")
            assert page.input_value("#build") == "original"
            assert page.is_disabled("#diff")
            page.set_input_files("#file", root / "bin/adaptive/bzImage")
            expect(page.locator("#identity")).to_contain_text("matched bzImage")
            assert page.input_value("#build") == "adaptive"
            page.set_input_files(
                "#file",
                dict(name="unknown", mimeType="application/octet-stream", buffer=b"unknown"),
            )
            page.wait_for_selector("#identity.error")
            assert "No source has been assigned" in page.inner_text("#identity")
            assert page.input_value("#build") == "adaptive"
            for name in (
                "control_o2",
                "guarded",
                "ascending",
                "adaptive_o2",
                "monotone",
                "confirm_o2",
            ):
                page.select_option("#build", name)
                assert "lib/sort.c" in page.inner_text("#response")
                page.click("#timing")
                assert page.locator(".measure").count() == 9
            fitted()
            print(width, "px passed", flush=True)
            page.close()
        browser.close()
        if errors:
            raise AssertionError(errors)


if __name__ == "__main__":
    test_ui()
