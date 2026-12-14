#!/usr/bin/env python3
"""Load the review app in a real browser, click every tab, and report console/page errors.

Runs the server against a COPY of the run data in a temp dir, so it can never
mutate your real annotations/axial codes. Usage: python3 tests/test_review_ui.py
"""
import json, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "error_discovery_data" / "run2"
PORT = 8799
URL = f"http://127.0.0.1:{PORT}/"
TABS = ["Map", "Trace", "Axial codes", "Judge", "Progress"]

errors: list[str] = []
DATA = None  # the temp copy dir the test's server uses (set in main)

def start_server():
    tmp = tempfile.mkdtemp(prefix="review_test_")
    copy = Path(tmp) / "run2"
    shutil.copytree(SRC, copy)
    (copy / "judge_labels.json").unlink(missing_ok=True)  # the test assumes nothing is labeled yet
    srv = subprocess.Popen(
        [sys.executable, str(REPO / "review" / "server.py"), "--data", str(copy), "--port", str(PORT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)
    return srv, copy

def jload(name):
    p = DATA / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None

def main():
    global DATA
    srv, copy = start_server()
    DATA = copy
    try:
        run_tests()
    finally:
        srv.terminate(); srv.wait()
    shutil.rmtree(copy.parent, ignore_errors=True)

def run_tests():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error",) else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(URL, wait_until="networkidle")
        page.wait_for_timeout(800)

        # 1. Map is the initial view; Trace renders a trace id and the review button.
        assert page.locator("main svg").count() == 1, "Map is not the initial view"
        page.click('button[data-view="trace"]'); page.wait_for_timeout(400)
        body = page.inner_text("main")
        assert "Mark reviewed" in body or "Reviewed" in body, f"Trace view missing review button. main={body[:200]!r}"
        assert page.locator("#rev").count() == 1, "Trace view #rev button missing"
        print("PASS  Trace view renders (review button present)")

        # 2. Each tab renders without throwing.
        for tab in TABS:
            page.click(f'button[data-view="{ "axial" if tab=="Axial codes" else "judge" if tab=="Judge" else tab.lower() }"]')
            page.wait_for_timeout(400)
            txt = page.inner_text("main")
            assert len(txt.strip()) > 20, f"tab {tab!r} rendered empty main"
            print(f"PASS  tab {tab!r} renders ({len(txt)} chars)")

        # 3. Set up Judge precondition: propose + accept all axial codes.
        page.click('button[data-view="axial"]'); page.wait_for_timeout(300)
        page.click("#axpropose"); page.wait_for_timeout(600)
        for _ in range(6):
            btn = page.locator(".axaccept").first
            if btn.count() == 0:
                break
            btn.click(); page.wait_for_timeout(300)
        page.click('button[data-view="judge"]'); page.wait_for_timeout(400)
        assert page.locator("#jnext").count() == 1, "Judge save/next button missing"
        assert page.locator("#jpassrest").count() == 1, "Judge 'Pass the rest' button missing"
        assert page.locator("#jnote").count() == 1, "Judge 'Note a new failure mode' button missing"
        assert page.locator("tr.jrow").count() >= 1, "Judge has no code rows to toggle"
        assert "Error rate" in page.inner_text("main"), "Judge rubric table missing 'Error rate' header"
        print("PASS  Judge view has dashboard + toggle rows + pass-the-rest + note button")

        # 4. All codes start Unset (—), not a fake PASS.
        active_count = page.locator("tr.jrow").count()
        unset = page.locator("tr.jrow td:nth-child(4) span", has_text="—").count()
        assert unset == active_count, f"expected all {active_count} rows Unset, got {unset}"
        print(f"PASS  Judge shows Unset (—) for all {active_count} codes before any verdict")

        # 5. Multi-select: toggle two codes FAIL with keys 1, 2.
        page.keyboard.press("1"); page.wait_for_timeout(150)
        page.keyboard.press("2"); page.wait_for_timeout(150)
        fails = page.locator("tr.jrow td:nth-child(4) span", has_text="FAIL").count()
        assert fails == 2, f"expected 2 FAIL rows after toggling, got {fails}"
        print("PASS  Judge multi-select (keys 1-9) toggles FAIL")

        # 6. 'Pass the rest' passes the un-failed codes and advances; going back shows them.
        pos_start = page.inner_text("#jpos")
        page.click("#jpassrest"); page.wait_for_timeout(700)
        assert page.inner_text("#jpos") != pos_start, "Pass the rest did not advance"
        page.click("#jprev"); page.wait_for_timeout(400)
        passes = page.locator("tr.jrow td:nth-child(4) span", has_text="PASS").count()
        fails2 = page.locator("tr.jrow td:nth-child(4) span", has_text="FAIL").count()
        unsets = page.locator("tr.jrow td:nth-child(4) span", has_text="—").count()
        assert fails2 == 2 and unsets == 0, f"after pass-the-rest: fails={fails2} unsets={unsets}"
        assert passes == active_count - 2, f"expected {active_count-2} PASS, got {passes}"
        # Verify it persisted to disk (the test owns this copy).
        jl = jload("judge_labels") or {}
        # #jpos is "1 of 96 · q001 · 2 fail(s)" — the trace id is the middle part.
        first_trace = page.inner_text("#jpos").split("·")[1].strip()
        disk_fails = [c for c, v in jl.items() if v.get(first_trace) == "fail"]
        assert len(disk_fails) == 2, f"judge_labels on disk has {len(disk_fails)} fails for {first_trace}, expected 2: {jl}"
        print(f"PASS  'Pass the rest' -> {passes} PASS + {fails2} FAIL; persisted to judge_labels.json ({first_trace})")

        # 7. Space saves and advances.
        pos_before = page.inner_text("#jpos")
        page.keyboard.press(" "); page.wait_for_timeout(700)
        pos_after = page.inner_text("#jpos")
        assert pos_after != pos_before, f"Space did not advance: {pos_before!r} -> {pos_after!r}"
        print("PASS  Judge Space save/advance work")

        # 7b. Revisiting a labeled trace and pressing A keeps its saved fails.
        page.click("#jprev"); page.wait_for_timeout(400)
        page.keyboard.press("a"); page.wait_for_timeout(700)
        kept = [c for c, v in jload("judge_labels").items() if v.get(first_trace) == "fail"]
        assert len(kept) == 2, f"A on a revisited trace lost fails: {kept}"
        print("PASS  A advances and keeps saved fails")

        # 8. 'Note a new failure mode' logs an open-coding note (NOT a new code).
        page.click("#jnote"); page.wait_for_timeout(200)
        page.fill("#jnotein", "suggested a gift that ignores the stated allergy")
        page.click("#jnotesave"); page.wait_for_timeout(600)
        codes_after = page.locator("tr.jrow").count()
        assert codes_after == active_count, f"note should not add a code: {active_count} -> {codes_after}"
        print("PASS  'Note a new failure mode' does NOT create an axial code")

        # 9. CONSISTENCY: the shared per-trace axial view includes the Judge-applied fails,
        #    and the note is readable as an open code — so Trace/Axial tabs show them too.
        apt = json.load(urllib.request.urlopen(URL + "api/axial_per_trace"))
        apt_fails = [e["slug"] for e in apt.get(first_trace, [])]
        assert apt_fails, f"axial_per_trace[{first_trace}] empty (Judge fails not shared): {list(apt)}"
        assert all(e["source"] == "judge" for e in apt.get(first_trace, [])), f"sources wrong: {apt.get(first_trace)}"
        print(f"PASS  consistency: axial_per_trace[{first_trace}] = {apt_fails} (source=judge)")
        ann = jload("annotations") or {}
        allergy = [tid for tid, r in ann.items() if any("allergy" in n.get("text", "") for n in r.get("notes", []))]
        assert allergy, "note about allergy not found in annotations"
        print(f"PASS  note persisted to annotations on trace(s) {allergy}")

        # 10. Deep links: a reload keeps the tab and trace; Back returns to the previous tab.
        for tab in ["map", "trace", "axial", "judge", "progress"]:
            page.click(f'button[data-view="{tab}"]')
            if tab in ("trace", "judge"):
                page.click("#next" if tab == "trace" else "#jnext"); page.wait_for_timeout(700)
            before = page.url
            page.reload(wait_until="networkidle"); page.wait_for_timeout(800)
            assert page.url == before and before.split("#")[1].split("/")[0] == tab, f"{tab}: {before} -> {page.url}"
            assert page.locator("button.on").get_attribute("data-view") == tab, f"reload lost tab {tab}"
        page.go_back(); page.wait_for_timeout(500)
        assert page.locator("button.on").get_attribute("data-view") == "judge", "Back did not return to Judge"
        page.goto(URL + "#trace/q007"); page.wait_for_timeout(500)
        assert page.inner_text("main h2") == "q007", "deep link to a trace failed"
        print("PASS  deep links survive reload, Back and direct URLs")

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
