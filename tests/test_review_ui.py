#!/usr/bin/env python3
"""Load the review app in a real browser, click every tab, and report console/page errors.

Run the server first:  python3 review/server.py --run run2 --port 8799
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8799/"
TABS = ["Map", "Trace", "Axial codes", "Judge", "Progress"]

errors: list[str] = []

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error",) else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(URL, wait_until="networkidle")
        page.wait_for_timeout(800)  # let the initial fetches settle

        # 1. Map is the initial view; Trace renders a trace id and the review button.
        assert page.locator("main svg").count() == 1, "Map is not the initial view"
        page.click('button[data-view="trace"]'); page.wait_for_timeout(400)
        body = page.inner_text("main")
        assert "Mark reviewed" in body or "Reviewed" in body, f"Trace view missing review button. main={body[:200]!r}"
        assert page.locator("#rev").count() == 1, "Trace view #rev button missing"
        print("PASS  Trace view renders (review button present)")

        # 2. Click each tab, confirm it renders without throwing and shows expected content.
        for tab in TABS:
            page.click(f'button[data-view="{ "axial" if tab=="Axial codes" else "judge" if tab=="Judge" else tab.lower() }"]')
            page.wait_for_timeout(400)
            txt = page.inner_text("main")
            assert len(txt.strip()) > 20, f"tab {tab!r} rendered empty main"
            print(f"PASS  tab {tab!r} renders ({len(txt)} chars)")

        # 3. Judge tab needs active axial codes. Set up the precondition: propose + accept all,
        #    the way a user would in the Axial codes tab. Then the Judge controls exist.
        page.click('button[data-view="axial"]')
        page.wait_for_timeout(300)
        page.click("#axpropose"); page.wait_for_timeout(600)
        for _ in range(6):
            btn = page.locator(".axaccept").first
            if btn.count() == 0:
                break
            btn.click(); page.wait_for_timeout(300)
        page.click('button[data-view="judge"]')
        page.wait_for_timeout(400)
        assert page.locator("#jpass").count() == 1, "Judge #jpass button missing"
        assert page.locator("#jfail").count() == 1, "Judge #jfail button missing"
        assert page.locator("#jnext").count() == 1, "Judge #jnext button missing"
        assert "Error rate" in page.inner_text("main"), "Judge rubric table missing 'Error rate' header"
        print("PASS  Judge view has dashboard + rubric + Pass/Fail/Next controls")

        # 4. Actually label a trace: click Fail, then Next, confirm no error and position advanced.
        before = page.inner_text("#jpos")
        page.click("#jfail")
        page.wait_for_timeout(500)
        after = page.inner_text("#jpos")
        print(f"      labeled: pos {before!r} -> {after!r}")
        page.click("#jnext")
        page.wait_for_timeout(400)
        moved = page.inner_text("#jpos")
        assert moved != before, f"Next did not advance position: {before!r} -> {moved!r}"
        print("PASS  Judge labeling + Next advance work")

        browser.close()

    real_errors = [e for e in errors if "404" not in e and "favicon" not in e.lower()]
    if real_errors:
        print("\nFAIL  browser errors:")
        for e in real_errors:
            print("   ", e)
        sys.exit(1)
    print("\nALL PASS — no console/page errors")

if __name__ == "__main__":
    main()