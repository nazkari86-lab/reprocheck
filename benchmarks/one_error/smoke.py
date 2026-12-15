"""Exercise the two offline fault demos and downloadable traces."""

from pathlib import Path
import argparse
import json

from playwright.sync_api import expect, sync_playwright


def exercise(browser, root, folder, width, single):
    page = browser.new_page(viewport={"width": width, "height": 950}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    part = page.locator("#guard")

    def get(x):
        return part.locator("#gr" + x)

    def snap(label):
        part.screenshot(path=folder / f"guard-{label}-{width}-{int(single)}.png")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert part.locator("button:visible,select:visible").evaluate_all(
            "xs=>xs.every(x=>x.getBoundingClientRect().left>=0 && x.getBoundingClientRect().right<=innerWidth+1)"
        )
        assert not errors, errors

    def save(k, file):
        with page.expect_download() as info:
            get(k).press("Enter")
        raw = info.value.path().read_bytes()
        dest = folder / ("guard-" + file + ".json")
        if dest.exists():
            assert dest.read_bytes() == raw
        dest.write_bytes(raw)
        return json.loads(raw)

    try:
        path = root / ("guard/GUARD.html" if single else "OPEN.html")
        page.goto(path.as_uri())
        expect(get("Fault")).to_have_accessible_name("Где исказить ответ")
        expect(get("Before")).to_contain_text("Gemma")
        expect(get("After")).to_contain_text("Llama")
        expect(get("Outcome")).to_contain_text("6192")
        snap("keys")
        get("Evidence").locator("summary").press("Enter")
        log = save("Save", "key-log")
        assert len(log["replies"]) == 7
        assert len(save("Panel", "key-panel")["edits"]) == 13
        get("Fault").select_option("-2")
        expect(get("After")).to_contain_text("Gemma")
        expect(get("Outcome")).to_contain_text("неверного лидера")
        save("Save", "two-errors")
        for i in ("-1", "0", "1", "2", "3"):
            get("Fault").select_option(i)
            expect(get("After")).to_contain_text("Llama")
        get("Votes").press("Space")
        expect(get("Votes")).to_have_attribute("aria-pressed", "true")
        expect(get("Before")).to_contain_text("Пять")
        expect(get("After")).to_contain_text("Четыре")
        expect(get("Outcome")).to_contain_text("№ 1")
        assert save("Save", "ballot-log")["ballots"] == 100
        assert len(save("Panel", "ballot-panel")["edits"]) == 9
        get("Evidence").locator("summary").press("Enter")
        snap("votes")
        choices = get("Grid").get_by_role("button")
        expect(choices).to_have_count(100)
        assert choices.evaluate_all(
            "xs=>xs.every(b=>b.getAttribute('aria-label') && b.getBoundingClientRect().height>=24)"
        )
        choices.first.press("ArrowRight")
        expect(choices.nth(1)).to_be_focused()
        choices.nth(1).press("Enter")
        expect(get("Outcome")).to_contain_text("из 52")
        choices.nth(1).press("End")
        expect(choices.last).to_be_focused()
        choices.last.press("ArrowUp")
        expect(choices.nth(89)).to_be_focused()
        choices.nth(89).press("Home")
        expect(choices.first).to_be_focused()
        assert choices.evaluate_all("""xs=>xs.every(b=>{
          if(b.getAttribute('aria-pressed')!=='true')b.click();
          return document.querySelector('#grAfter').textContent.includes('Четыре') &&
          document.querySelectorAll('#grGrid [aria-pressed=true]').length===1;
        })""")
        get("Clear").press("Enter")
        expect(get("Cost")).to_contain_text("151")
        get("Results").locator("summary").press("Space")
        expect(get("Bars")).to_contain_text("7,03%")
        get("Size").select_option("1")
        expect(get("Bars")).to_contain_text("44,70%")
        get("Split").select_option("dev")
        get("Size").select_option("33")
        expect(get("Bars")).to_contain_text("8,54%")
        snap("results")
        get("Keys").press("Enter")
        expect(get("Grid")).to_be_hidden()
        assert not errors, errors
        print(
            "PASS",
            width,
            path.name,
            "offline, keys, two errors, 100 vote positions, exports, risk table, keyboard",
            flush=True,
        )
    finally:
        page.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--snapshots", type=Path, required=True)
    ap.add_argument("--chromium", type=Path, required=True)
    a = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path=str(a.chromium))
        for width in (390, 1400):
            for single in (False, True):
                exercise(b, a.root, a.snapshots, width, single)
        b.close()
