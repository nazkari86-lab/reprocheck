"""Exercise both offline readers, verify replay and safe public export."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(browser, root, out, width, single):
    page = browser.new_page(
        viewport={"width": width, "height": 960}, offline=True, accept_downloads=True
    )
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("blob:", "file:")) else None,
    )
    page.goto((root / ("ceiling/CEILING.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#ceiling")

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            sec.screenshot(path=out / f"hc-{name}-{width}.png")

    try:
        pick = sec.get_by_role("combobox", name="Тест", exact=True)
        expect(page.locator("#hcFraction")).to_have_text("4 из 6", timeout=4000)
        assert pick.locator("option").count() == 940 and pick.input_value() == "ElectricDevices/112"
        assert sec.locator('li[data-hc="visible"]').count() == 4
        shot("entry")
        first = sec.get_by_role("radio", name="Ни одного")
        first.press("Space")
        expect(first).to_be_checked()
        expect(page.locator("#hcFraction")).to_have_text("1 из 6")
        expect(page.locator("#hcBound")).to_contain_text("+0")
        first.press("ArrowRight")
        expect(page.locator("#hcFraction")).to_have_text("4 из 6")
        sec.get_by_role("button", name="Другой возможный исход").press("Enter")
        expect(page.locator("#hcStatus")).to_contain_text("симуляция")
        page.locator("#hcOriginal").press("Space")
        expect(page.locator("#hcStatus")).to_contain_text("архива")
        with page.expect_download() as download:
            sec.get_by_role("button", name="Скачать прогнозы").click()
        raw = json.loads(download.value.path().read_bytes())
        assert set(raw) == {"models", "rows"} and len(raw["rows"]) == 32
        if not single and width == 1400:
            download.value.save_as(out / "hc-panel.json")
        pick.select_option("Beef/0")
        page.locator("#hcTheory summary").press("Enter")
        shot("theory")
        page.locator("#hcTheory summary").press("Space")
        page.locator("#hcStudy summary").press("Enter")
        page.locator("#hcRun").press("Enter")
        expect(page.locator("#hcReplay")).to_have_attribute("data-state", "ok", timeout=15000)
        shot("replay")
        assert not errors, errors
        print(
            "PASS",
            width,
            "single" if single else "integrated",
            "940 panels, 2 limits, keyboard, offline, export",
            flush=True,
        )
    except Exception:
        print(errors, page.locator("#hcReplay").inner_text(), flush=True)
        page.screenshot(path=out / f"hc-fail-{width}.png")
        raise
    finally:
        page.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--snapshots", type=Path, required=True)
    p.add_argument("--chromium", type=Path, required=True)
    args = p.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=str(args.chromium), headless=True)
        for width in (390, 1400):
            for single in (False, True):
                check(browser, args.root, args.snapshots, width, single)
        browser.close()
