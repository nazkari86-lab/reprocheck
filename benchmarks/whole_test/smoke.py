"""Keyboard, export hash, tamper detection and offline layout for both whole-test readers."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(browser, folder, out, width, single):
    page = browser.new_page(viewport=dict(width=width, height=940), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((folder / ("whole/WHOLE.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#whole")
    sec.get_by_role("heading", name="Один ответ на весь тест").wait_for()

    def shot(label):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            sec.screenshot(path=out / f"whole-{label}-{width}.png")

    try:
        p = sec.get_by_role("combobox", name="Сравниваемые модели")
        ref = sec.get_by_role("combobox", name="С чем сравнить")
        expect(sec.locator("#wtDelta")).to_have_text("+12,90 п. п.")
        shot("entry")
        if not single:
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=out / f"landing-{width}.png")
        p.select_option("transfer")
        expect(sec.locator("#wtDelta")).to_have_text("+11,21 п. п.")
        ref.select_option("challenge")
        expect(sec.locator("#wtDelta")).to_have_text("−1,05 п. п.")
        p.select_option("repeat")
        expect(sec.locator("#wtDelta")).to_have_text("+3,16 п. п.")
        loss = sec.get_by_role("button", name="Показать проигрыш", exact=True)
        loss.press("Space")
        expect(loss).to_be_focused()
        expect(sec.locator("#wtOutcome")).to_have_attribute("data-sign", "loss")
        shot("loss")
        sec.get_by_role("button", name="Вернуть основной опыт").press("Enter")
        sec.locator("#wtCases summary").press("Space")
        task = sec.get_by_role("combobox", name="Задача TabRepo")
        expect(task.locator("option")).to_have_count(39)
        for key in ("repeat", "transfer"):
            p.select_option(key)
            task.select_option("2dplanes")
            with page.expect_download() as response:
                sec.get_by_role("button", name="Скачать прогнозы задачи").press("Enter")
            s = response.value.path().read_bytes()
            expected = json.loads((Path(__file__).parent / "forecast.json").read_bytes())["tasks"][
                key
            ]["2dplanes"]
            assert sha256(s).hexdigest() == expected["panel"]
            (out / ("whole-" + key + ".json")).write_bytes(s)
        task.select_option("Satellite")
        expect(sec.locator("#wtRecord")).to_contain_text("всегда воздерживаются")
        sec.get_by_role("button", name="Худший случай").press("Enter")
        expect(sec.locator("#wtRecord")).to_contain_text("Разница −")
        sec.get_by_role("button", name="Лучший случай").press("Enter")
        expect(sec.locator("#wtRecord")).to_contain_text("Разница +")
        trim = sec.get_by_role("slider", name="Убрать из расчёта")
        for _ in range(5):
            trim.press("ArrowRight")
        expect(sec.locator("#wtSensitivity")).to_contain_text("Осталось задач — 38")
        shot("cases")
        sec.locator("#wtCases summary").press("Enter")
        sec.get_by_role("link", name="допущениях о знаниях читателя").press("Enter")
        expect(sec.locator("#wtBand")).to_contain_text("68,83 %")
        sec.get_by_role("combobox", name="Число расхождений при анализе").select_option("1")
        expect(sec.locator("#wtRadius")).to_contain_text("5,867 %")
        expect(sec.locator("#wtBand")).to_contain_text("43,63 %")
        sec.locator("#wtProof summary").press("Space")
        test = sec.get_by_role("button", name="Пересчитать весь опыт")
        test.press("Space")
        expect(sec.locator("#wtStatus")).to_contain_text("Точные средние и границы совпали")
        shot("proof")
        if single:
            raw = page.locator("#wtData").text_content()
            data = json.loads(base64.b64decode(raw))
            data["profiles"]["main/1"]["protected"]["lower"] = "1"
            replacement = base64.b64encode(json.dumps(data).encode()).decode()
            page.set_content((folder / "whole/WHOLE.html").read_text().replace(raw, replacement))
            sec.locator("#wtProof summary").press("Enter")
            test.press("Enter")
            expect(sec.locator("#wtStatus")).to_contain_text("не пройдена")
        assert not errors, errors
        print(
            "PASS",
            width,
            "standalone, false band rejected" if single else "integrated",
            "82 task pairs, 8 envelopes, keyboard, export",
            flush=True,
        )
    except Exception:
        print(errors, flush=True)
        page.screenshot(path=out / f"whole-fail-{width}.png")
        raise
    finally:
        page.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--snapshots", type=Path, required=True)
    ap.add_argument("--chromium", type=Path, required=True)
    args = ap.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(args.chromium), headless=True)
        for width in [390, 1400]:
            for single in [False, True]:
                run(browser, args.root, args.snapshots, width, single)
        browser.close()
