"""Exercise both offline readers, real computations and valid-but-unlinked control."""

from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import argparse
import json


def check(browser, root, width, standalone, snapshots):
    page = browser.new_page(
        viewport=dict(width=width, height=920), offline=True, accept_downloads=True
    )
    problems = []
    page.on("pageerror", lambda ex: problems.append(str(ex)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: problems.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((root / ("two-orders/CHECK.html" if standalone else "OPEN.html")).as_uri())
    sec = page.locator("#double")
    submit = sec.get_by_role("button", name="Проверить обе таблицы", exact=True)
    choose = sec.get_by_role("combobox", name="Пример двух рейтингов")
    target = sec.locator("#drStatus")

    def verify(expected="ok"):
        submit.press("Enter")
        try:
            expect(submit).to_be_enabled(timeout=30000)
            expect(target).to_have_attribute("data-state", expected, timeout=5000)
            assert target.get_attribute("data-state") == expected, target.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        except Exception:
            print(problems, target.inner_text(), flush=True)
            raise

    def snap(name):
        if not standalone:
            sec.screenshot(path=snapshots / f"{name}-{width}.png")

    for mode, size in [("Только A", 2), ("Только B", 3), ("Оба", 1)]:
        sec.get_by_role("button", name=mode, exact=True).press("Space")
        expect(sec.locator("#drNumber")).to_have_text(f"{size} из 4")
        expect(sec.locator('[data-match="true"]')).to_have_count(size)
    expect(sec.locator('[data-match="true"] b')).to_have_text("1 · 0")
    verify()
    snap("pair")
    sec.get_by_role("button", name="Подменить вторую таблицу").press("Enter")
    verify("bad")
    expect(target).to_contain_text("Оба рейтинга проходят")
    sec.get_by_role("button", name="Вернуть исходную пару").press("Enter")
    verify()
    sec.locator("summary").press("Enter")
    with page.expect_download() as dl:
        sec.get_by_role("button", name="Скачать views.json").press("Enter")
    assert dl.value.suggested_filename == "views.json"
    exported = snapshots / "views.json"
    dl.value.save_as(exported)
    assert json.loads(exported.read_bytes())["A"]["order"] == [[1, 2]]
    sec.locator("summary").press("Space")
    cases = ["MNLI_test"] if standalone else ["MNLI_test", "SNLI_test", "MNLI_dev", "SNLI_dev"]
    for name in cases:
        choose.select_option(name)
        for cut in ("Все места", "Победитель"):
            sec.get_by_role("button", name=cut, exact=True).press("Space")
            expect(target).to_have_attribute("data-state", "idle")
            verify()
            if cut == "Все места" and name == "MNLI_test":
                expect(sec.locator("#drNumber")).to_contain_text("5,43")
                snap("actual")
            if cut == "Победитель" and name.startswith("MNLI"):
                expect(sec.locator("#drNumber")).to_have_text("0 %")
    assert not problems, problems
    print(
        "PASS",
        width,
        "standalone" if standalone else "integrated",
        len(cases) * 2,
        "real pairs, control, keyboard, download and offline",
        flush=True,
    )
    page.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--snapshots", required=True, type=Path)
    ap.add_argument("--chromium")
    args = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (390, 1400):
            for single in (False, True):
                check(browser, args.root.resolve(), width, single, args.snapshots)
        browser.close()
