"""Offline display and per-panel agreement in system Chromium."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent


def check(browser, root, out, width, single):
    page = browser.new_page(
        viewport={"width": width, "height": 920}, offline=True, accept_downloads=True
    )
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((root / ("stopping/STOP.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#stop")
    ex = sec.get_by_role("combobox", name="Пример", exact=True)

    def snap(label):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), errors
        if not single:
            sec.screenshot(path=out / f"stop-{label}-{width}.png")

    try:
        expect(page.locator("#spCompare")).to_have_attribute("data-state", "ok", timeout=7000)
        assert ex.input_value() == "FordB/13"
        vals = sec.locator(".spCount b")
        assert vals.all_inner_texts() == ["5", "0"]
        assert (
            sec.locator(".spOrder").nth(0).inner_text()
            == sec.locator(".spOrder").nth(1).inner_text()
        )
        expect(page.locator("#spWhy")).to_contain_text("42")
        assert ex.locator("option").count() == 884
        snap("entry")
        page.locator("#spProof summary").press("Enter")
        btn = sec.get_by_role("button", name="Выбрать задание 1", exact=True)
        btn.press("Space")
        expect(btn).to_be_focused()
        flip = page.locator("#spFlip")
        flip.press("Space")
        expect(page.locator("#spMeta")).to_contain_text("Изменённый")
        page.locator("#spReset").click()
        assert vals.all_inner_texts() == ["5", "0"]
        with page.expect_download() as dl:
            page.locator("#spSave").click()
        raw = json.loads(dl.value.path().read_bytes())
        assert set(raw) == {"models", "rows"} and len(raw["rows"]) == 31
        if not single and width == 1400:
            dl.value.save_as(out / "stop-panel.json")
        snap("proof")
        ex.select_option("toy")
        assert vals.all_inner_texts() == ["4", "0"]
        expect(page.locator("#spWhy")).to_contain_text("13")
        ex.select_option("Coffee/0")
        expect(flip).to_be_disabled()
        assert vals.all_inner_texts() == ["0", "0"]
        page.locator("#spNext").press("Enter")
        assert ex.input_value() == "DistalPhalanxOutlineCorrect/3"
        snap("long")
        page.locator("#spProof summary").press("Space")
        page.locator("#spStudy summary").press("Enter")
        page.locator("#spRun").press("Enter")
        expect(page.locator("#spReplay")).to_have_attribute("data-state", "ok", timeout=35000)
        snap("replay")
        page.locator("#spStudy summary").press("Space")
        page.locator("#spTransfer summary").press("Enter")
        page.locator("#spRunMore").press("Enter")
        expect(page.locator("#spAgain")).to_have_attribute("data-state", "ok", timeout=35000)
        expect(page.locator("#spOtherBars")).to_contain_text("51,36")
        snap("transfer")
        if single and width == 1400:
            entries = page.evaluate("""() => {
              const input=document.getElementById('spExample'),res={};
              for(const opt of input.options){
                if(opt.value==='toy')continue;
                input.value=opt.value;
                input.dispatchEvent(new Event('change'));
                res[opt.value]=Array.from(document.querySelectorAll('.spSide'),card=>[
                  Number(card.querySelector('.spCount b').textContent),
                  Number(card.querySelector('.spDesc').textContent.match(/[0-6]/)[0]),
                  card.querySelectorAll('.spCells .spKnown').length
                ]);
              }return res;
            }""")
            data = json.loads((HERE / "pool-results.json").read_bytes())["cases"]
            assert entries == {
                name: [[row["support"][p][i] for i in (2, 1, 2)] for p in ["local", "pool"]]
                for name, row in data.items()
            }
        assert not errors, errors
        print(
            "PASS",
            width,
            "standalone" if single else "integrated",
            "offline, keyboard, export, counterfactual, 883 cases, all policy totals",
            flush=True,
        )
    except Exception:
        print(errors, page.locator("#spReplay").inner_text(), flush=True)
        page.screenshot(path=out / f"stop-failed-{width}.png")
        raise
    finally:
        page.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--snapshots", type=Path, required=True)
    ap.add_argument("--chromium", type=Path, required=True)
    opts = ap.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=str(opts.chromium), headless=True)
        for width in [390, 1400]:
            for single in [False, True]:
                check(browser, opts.root, opts.snapshots, width, single)
        browser.close()
