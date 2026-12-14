"""Test both offline readers, keyboard controls and deliberate dual tampering."""

from pathlib import Path
from playwright.sync_api import expect, sync_playwright
import argparse
import base64
import json


def run(browser, folder, out, width, single):
    page = browser.new_page(viewport=dict(width=width, height=930), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((folder / ("coin/COIN.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#coin")
    pair = sec.get_by_role("combobox", name="Пара моделей и выборка")
    q = sec.get_by_role("combobox", name="Вероятность ответа до публикации")

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            sec.screenshot(path=out / f"pc-{name}-{width}.png")

    try:
        assert pair.input_value() == "initial" and q.is_disabled()
        expect(sec.locator("#pcRows")).to_contain_text("46,26 %")
        expect(sec.locator("#pcCount")).to_have_text("249 из 869")
        shot("entry")
        transfer = sec.get_by_role("button", name="Показать провал переноса")
        transfer.press("Enter")
        expect(transfer).to_be_focused()
        assert q.input_value() == "6" and q.is_enabled()
        expect(sec.locator("#pcCount")).to_have_text("938 из 957")
        expect(sec.locator("#pcWhy")).to_contain_text("279")
        expect(sec.locator("#pcDelta")).to_contain_text("+0,47")
        shot("transfer")
        sec.get_by_role("button", name="Сравнить с первой парой").press("Space")
        expect(sec.locator("#pcDelta")).to_contain_text("+3,54")
        for k, n in (("repeat", 868), ("transfer", 957)):
            pair.select_option(k)
            for i in ("3", "6", "10"):
                q.select_option(i)
                expect(sec.locator("#pcCount")).to_contain_text("из " + str(n))
        expect(sec.locator("#pcDelta")).to_contain_text("0,00")
        pair.select_option("initial")
        assert q.is_disabled() and q.input_value() == "3"
        sec.locator("#pcHow summary").press("Enter")
        gap = sec.get_by_role("combobox", name="Разрыв в примере")
        assert gap.input_value() == "4"
        for g, m in ((4, 9), (0, 0), (2, 23), (6, 23), (4, 9)):
            gap.select_option(str(g))
            assert sec.locator(".pcYes").count() == m
            expect(sec.locator("#pcOdds")).to_contain_text(f"{m} случаях")
        sec.locator("#pcStress summary").press("Enter")
        change = sec.get_by_role("combobox", name="Связь между шестью ответами")
        expect(sec.locator("#pcRatio")).to_contain_text("Ровно на пределе")
        change.select_option("1")
        expect(sec.locator("#pcRatio")).to_contain_text("Предел 1,25 нарушен")
        expect(sec.locator("#pcRatio")).to_contain_text(
            f"{394999917 / 315999926:.9f}".replace(".", ",")
        )
        change.select_option("500000")
        expect(sec.locator("#pcRatio")).to_contain_text(f"{707 / 558:.9f}".replace(".", ","))
        expect(sec.locator("#pcMarg")).to_contain_text("все 6 распределений")
        sec.locator("#pcMethod summary").press("Enter")
        check = sec.get_by_role("button", name="Проверить 198 границ")
        check.press("Space")
        expect(sec.locator("#pcVerification")).to_contain_text("Все 7 сравнений пересчитаны точно.")
        shot("verified")
        if single:
            original = page.locator("#pcData").text_content()
            data = json.loads(base64.b64decode(original))
            data["rules"]["3"][6]["preserve"]["dual"]["0/0/0/hi"] = "2/23"
            replacement = base64.b64encode(json.dumps(data).encode()).decode()
            page.set_content((folder / "coin/COIN.html").read_text().replace(original, replacement))
            sec.locator("#pcMethod summary").press("Enter")
            check.press("Enter")
            expect(sec.locator("#pcVerification")).to_contain_text("Проверка не пройдена")
        assert not errors, errors
        print(
            "PASS",
            width,
            "standalone + false bound rejected" if single else "integrated",
            flush=True,
        )
    except Exception:
        print(errors, flush=True)
        page.screenshot(path=out / f"pc-fail-{width}.png")
        raise
    finally:
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--chromium", type=Path, required=True)
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(args.chromium), headless=True)
        for width in [390, 1400]:
            for single in [False, True]:
                run(browser, args.root, args.snapshots, width, single)
        browser.close()
