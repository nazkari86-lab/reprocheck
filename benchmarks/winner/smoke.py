"""Offline keyboard, arithmetic, export and layout checks for both readers."""

import argparse
from hashlib import sha256
import base64
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(browser, folder, out, width, single):
    page = browser.new_page(viewport=dict(width=width, height=960), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    path = folder / ("winner/WINNER.html" if single else "OPEN.html")
    page.goto(path.as_uri())
    sec = page.locator("#winner")

    def shot(label):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            page.screenshot(path=out / f"winner-{label}-{width}.png")

    try:
        sec.get_by_role("heading", name="Когда можно назвать победителя?").wait_for()
        expect(sec.locator("#wnCheck")).to_contain_text("222")
        expect(sec.locator("#wnMean")).to_have_text("7,85 %")
        expect(sec.locator("#wnBefore")).to_contain_text("19 из 37")
        shot("entry")
        p = sec.get_by_role("combobox", name="Состав участников")
        mode = sec.get_by_role("combobox", name="Какие исправления учитывать")
        for panel, vals in [
            ("diverse", ["19,33", "19,78", "14,95"]),
            ("main", ["7,85", "8,40", "2,55"]),
        ]:
            p.select_option(panel)
            for m, v in zip(["hash-1", "hash-0", "stress-1"], vals, strict=True):
                mode.select_option(m)
                expect(sec.locator("#wnMean")).to_have_text(v + " %")
        mode.select_option("hash-1")
        sec.locator("#wnExplore summary").press("Space")
        tasks = sec.get_by_role("combobox", name="Набор данных")
        expect(tasks.locator("option")).to_have_count(37)
        expect(sec.locator("#wnDetail")).to_contain_text("10,57 %")
        expect(sec.locator("#wnLimit")).to_contain_text("35,03 %")
        sec.get_by_role("button", name="Предел ниже 1 %").press("Enter")
        expect(tasks).to_have_value("Indian_pines")
        expect(sec.locator("#wnTable")).to_contain_text("0,0")
        sec.get_by_role("button", name="Найти ничью").press("Enter")
        expect(sec.locator("#wnDetail")).to_contain_text("Ничья")
        mixed = sec.get_by_role("button", name="Самое большое завышение")
        mixed.press("Space")
        expect(mixed).to_be_focused()
        expect(tasks).to_have_value("Traffic_violations")
        page.locator("#wnExplore").evaluate("e=>e.scrollIntoView()")
        shot("detail")
        for panel, m, cols in [("main", "hash-1", [0, 1, 2]), ("diverse", "stress-1", [0, 3, 4])]:
            p.select_option(panel)
            mode.select_option(m)
            tasks.select_option("Traffic_violations")
            with page.expect_download() as file:
                sec.get_by_role("button", name="Скачать прогнозы для CLI").press("Enter")
            raw = file.value.path().read_bytes()
            obj = json.loads(raw)
            assert list(obj) == ["groups", "models", "rows"]
            name = "Traffic_violations"
            public = json.loads((Path(__file__).parent / "forecast.json").read_bytes())["tasks"][
                name
            ]
            rows = [[row[i] for i in cols] for row in public["rows"]]
            order = sorted(
                range(len(rows)),
                key=lambda i: (
                    rows[i] if m.startswith("stress") else [],
                    sha256(f"rc53/{name}/{i}".encode()).digest(),
                ),
            )
            assert obj["rows"] == rows and all(
                obj["groups"][i] == j // 8 for j, i in enumerate(order)
            )
            (out / ("winner-" + panel + ".json")).write_bytes(raw)
        sec.locator("#wnExplore summary").press("Enter")
        sec.locator("#wnExample summary").press("Space")
        slider = sec.get_by_role("slider", name="Шаг исправления")
        for i, x in enumerate(["3,8125", "2,25", "1", "0", "0"]):
            if i:
                slider.press("ArrowRight")
            expect(sec.locator("#wnTruth")).to_contain_text("— " + x + ".")
        expect(sec.locator("#wnStory")).to_contain_text("лидирует B")
        slider.press("Home")
        page.locator("#wnExample").evaluate("e=>e.scrollIntoView()")
        shot("toy")
        assert not errors, errors
        if single and width == 390:
            raw = sec.page.locator("#wnData").text_content()
            obj = json.loads(base64.b64decode(raw))
            obj["data"]["Traffic_violations"]["results"]["main-hash-1"]["exact"] = "0"
            page.set_content(
                path.read_text().replace(raw, base64.b64encode(json.dumps(obj).encode()).decode())
            )
            expect(sec.locator("#wnCheck")).to_contain_text("не прошёл")
            assert len(errors) == 1 and "mismatch" in errors[0], errors
        print(
            "PASS",
            width,
            "single" if single else "integrated",
            "222 decisions, keyboard, toy and 2 exports",
            flush=True,
        )
    except Exception:
        print(errors, flush=True)
        page.screenshot(path=out / f"winner-fail-{width}.png")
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
