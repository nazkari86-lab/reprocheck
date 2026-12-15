"""Exercise both self-contained readers offline, including controls and downloads."""

from pathlib import Path
import argparse
import json
from playwright.sync_api import sync_playwright, expect


def exercise(browser, root, folder, width, single):
    page = browser.new_page(viewport={"width": width, "height": 970}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    section = page.locator("#errata")

    def get(k):
        return section.locator("#er" + k)

    def shot(label):
        section.screenshot(path=folder / f"{label}-{width}-{int(single)}.png")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert section.locator("button:visible,select:visible").evaluate_all(
            "xs=>xs.every(x=>x.getBoundingClientRect().right<=innerWidth+1)"
        )

    try:
        file = root / ("errata/ERRATA.html" if single else "OPEN.html")
        page.goto(file.as_uri())
        assert not errors, errors
        expect(get("N")).to_have_text("21 из 50")
        expect(get("Lead")).to_contain_text("Llama 8B опережает")
        shot("original")
        get("One").press("Enter")
        expect(get("Lead")).to_contain_text("Gemma 4B опережает")
        expect(get("One")).to_have_attribute("aria-pressed", "true")
        get("All").press("Space")
        expect(get("Rank")).to_contain_text("204")
        get("Counts").locator("summary").press("Enter")
        expect(get("Distribution")).to_contain_text("640")
        get("Apply").press("Enter")
        expect(get("Result")).to_contain_text("выше Gemma")
        expect(get("Apply")).to_have_accessible_name("Отменить правку")
        get("Apply").press("Enter")
        expect(get("Result")).to_contain_text("ничья")
        dots = get("Dots").get_by_role("button")
        expect(dots).to_have_count(50)
        assert all(dots.nth(i).get_attribute("aria-label") for i in range(50))
        dots.first.press("End")
        expect(dots.last).to_be_focused()
        expect(get("Title")).to_have_text("Можно пропустить")
        expect(get("Apply")).to_be_hidden()
        dots.last.press("Home")
        dots.first.press("ArrowDown")
        expect(dots.nth(10)).to_be_focused()
        section.get_by_label("Вопрос и предлагаемое действие").select_option("11331")
        expect(get("Title")).to_contain_text("Инженерия")
        get("Apply").press("Space")
        expect(get("Result")).to_contain_text("ничья")
        get("Reset").press("Enter")
        get("Evidence").locator("summary").press("Enter")
        get("CLI").locator("summary").press("Enter")
        for control, k in [("Save", "panel"), ("Proof", "report")]:
            with page.expect_download() as download:
                get(control).press("Enter")
            raw = download.value.path().read_bytes()
            assert json.loads(raw) == json.loads(
                (Path(__file__).parent / (k + ".json")).read_bytes()
            )
            (folder / ("export-" + k + ".json")).write_bytes(raw)
        shot("expanded")
        assert not errors, errors
        print(
            "PASS",
            width,
            file.name,
            "no requests, keyboard, 50 accessible controls, both exports",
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
        b = p.chromium.launch(executable_path=str(a.chromium), headless=True)
        for width in [390, 1400]:
            for single in [False, True]:
                exercise(b, a.root, a.snapshots, width, single)
        b.close()
