"""Offline integrated and standalone interaction tests."""

import argparse
from hashlib import sha256
from pathlib import Path
import base64
import re
import json

from playwright.sync_api import sync_playwright, expect


def run(browser, folder, out, width, single):
    page = browser.new_page(viewport=dict(width=width, height=940), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    path = folder / ("translations/TRANSLATIONS.html" if single else "OPEN.html")
    page.goto(path.as_uri())
    sec = page.locator("#translations")

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            page.screenshot(path=out / f"tr-{name}-{width}.png")

    def choose(name):
        return sec.get_by_role("combobox", name=name)

    try:
        sec.get_by_role("heading", name="Один вопрос на шести языках").wait_for()
        expect(sec.locator("#trStatus")).to_contain_text("756")
        expect(sec.locator("#trFirst")).to_have_text("Gemma 4B и Phi-4 mini")
        shot("start")
        sec.get_by_role("button", name="Изменить правило подсчёта").press("Enter")
        expect(sec.locator("#trFirst")).to_have_text("Phi-4 mini")
        expect(sec.locator("#trNote")).to_contain_text("+28")
        shot("changed")
        sel = choose("Правило оценки или состав языков")
        sel.select_option("ar")
        expect(sec.locator("#trFirst")).to_have_text("Llama 8B")
        sel.select_option("ru")
        expect(sec.locator("#trFirst")).to_have_text("Gemma 4B")
        sec.get_by_role("button", name="Проверить на новых предметах").press("Enter")
        expect(sec.locator("#trFirst")).to_have_text("Llama 8B")
        expect(choose("Набор вопросов")).to_be_focused()
        sec.locator("#trCase").press("Space")
        expect(sec.locator("#trAudit summary")).to_be_focused()
        expect(sec.locator("#trExplain")).to_contain_text("исправлений — 5")
        expect(sec.locator("#trExplain")).to_contain_text("28 локальных")
        expect(sec.locator("#trAlternative")).to_contain_text("потребуется 4")
        move = sec.get_by_role("slider", name="Применить правки по шагам")
        move.press("ArrowRight")
        expect(sec.locator("#trStep")).to_contain_text("10049")
        sec.get_by_role("button", name="Следующий шаг").press("Enter")
        expect(move).to_have_value("2")
        sec.get_by_role("button", name="Применить все").press("Enter")
        expect(move).to_have_value("29")
        expect(sec.locator("#trEnd")).to_be_disabled()
        expect(sec.locator("#trStep")).to_have_text(re.compile(".*(равны|Впереди).*"))
        shot("proof")
        sec.get_by_role("button", name="Сбросить правки").press("Enter")
        expect(move).to_have_value("0")
        choose("Допустимые локальные правки").select_option("0")
        expect(sec.locator("#trExplain")).to_contain_text("исправлений — 12")
        choose("Пара моделей").select_option("12")
        expect(sec.locator("#trExplain")).to_contain_text("исправлений — 4")
        sec.locator("#trMethods summary").press("Enter")
        ref = json.loads((Path(__file__).parent / "formats.json").read_bytes())
        for sub, policy, part in [
            ("computer_science", "published", "primary"),
            ("economics", "flex", "primary"),
            ("transfer", "space", "transfer"),
        ]:
            choose("Набор вопросов").select_option(sub)
            sel.select_option(policy)
            with page.expect_download() as download:
                sec.get_by_role("button", name="Скачать таблицу для ReproCheck").press("Enter")
            raw = download.value.path().read_bytes()
            full = json.loads(raw)
            mask = json.loads((Path(__file__).parents[1] / "errata/panel.json").read_bytes())
            slots = {i: t for block in mask["subjects"].values() for i, _, _, t in block}
            for item in full["items"]:
                assert item.pop() == slots[item[0]]
            original = (json.dumps(full, sort_keys=True, separators=(",", ":")) + "\n").encode()
            assert sha256(original).hexdigest() == ref[part]["decisions"][sub][policy]["panel"]
            (out / ("tr-" + sub + ".json")).write_bytes(raw)
        shot("methods")
        assert not errors, errors
        if width == 390 and single:
            raw = page.locator("#trData").text_content()
            obj = json.loads(base64.b64decode(raw))
            obj["forms"]["primary"]["decisions"]["economics"]["published"]["pairs"]["03"][
                "settings"
            ][0]["example"]["margin_after"] = 9
            page.set_content(
                path.read_text().replace(raw, base64.b64encode(json.dumps(obj).encode()).decode())
            )
            expect(sec.locator("#trFirst")).to_contain_text("Ошибка")
            assert len(errors) == 1 and "inconsistent witness" in errors[0], errors
        print(
            "PASS",
            width,
            "single" if single else "combined",
            "756 edit sets, keyboard, language choice, 3 exports",
            flush=True,
        )
    except Exception:
        print(errors, flush=True)
        page.screenshot(path=out / f"tr-fail-{width}.png")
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
