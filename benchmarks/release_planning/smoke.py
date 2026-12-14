"""Exercise the browser planner without network, including imported public rows."""

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent


def check(browser, root, width, single, out):
    page = browser.new_page(
        viewport={"width": width, "height": 915}, offline=True, accept_downloads=True
    )
    problems = []
    page.on("pageerror", lambda ex: problems.append(str(ex)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: problems.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((root / ("planner/PLAN.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#plan")
    select = sec.get_by_role("combobox", name="Данные для плана")
    strict = sec.get_by_role("checkbox")
    cap = sec.get_by_role("slider", name="Средняя прибавка, в ответах")
    reports = json.loads((HERE / "predictions.json").read_bytes())

    def state():
        try:
            expect(sec.locator("#plInfo")).to_have_attribute("data-state", "ok", timeout=9000)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        except Exception:
            print(problems, sec.locator("#plInfo").inner_text(), flush=True)
            raise

    def at(a, b):
        return sec.locator(f'#plMatrix button[data-a="{a}"][data-b="{b}"]')

    def snap(s):
        if not single:
            sec.screenshot(path=out / f"planner-{s}-{width}.png")

    state()
    for name in ("SNLI_test", "MNLI_test", "SNLI_dev", "MNLI_dev"):
        select.select_option(name)
        state()
        profile = reports[name]["forecast"]
        options = profile["options"]
        expect(sec.locator("#plMatrix button")).to_have_count(len(options))
        for row in options:
            expect(at(*row["cuts"])).to_have_text(str(row["max_forced"]))
        expect(at(*profile["recommended"])).to_have_attribute("aria-pressed", "true")
        strict.press("Space")
        expect(at(*profile["expected_only"])).to_have_attribute("aria-pressed", "true")
        strict.press("Space")
        sec.get_by_role("button", name="Оба полностью").press("Enter")
        expect(sec.locator("#plWorst")).to_have_text(
            f"{options[-1]['max_forced']} из {profile['edits']}"
        )
        if name == "SNLI_test":
            snap("full")
            expect(sec.locator("#plResult")).to_contain_text("149")
            expect(sec.locator("#plTies")).to_contain_text("от 0 до +2")
            expect(sec.locator("#plProb")).to_contain_text("4,18")
        sec.get_by_role("button", name="К рекомендации").press("Enter")
        expect(at(*profile["recommended"])).to_have_attribute("aria-pressed", "true")
        cap.press("Home")
        expect(sec.locator("#plAmount")).to_have_text("0,00")
        cap.press("End")
        expect(sec.locator("#plAmount")).to_have_text("5,00")
        cap.fill("1000")
        if name == "SNLI_test":
            snap("best")
            page.screenshot(path=out / f"planner-page-{width}.png")
        state()
    if not single:
        sec.get_by_role("button", name="Проверить исходную пару рейтингов").press("Enter")
        expect(page.locator("#drData")).to_have_value("MNLI_dev")
    select.select_option("toy")
    state()
    expect(at(0, 0)).to_have_attribute("aria-pressed", "true")
    strict.press("Space")
    expect(at(2, 2)).to_have_attribute("aria-pressed", "true")
    strict.press("Space")
    sec.locator("#plMethod summary").press("Enter")
    expect(sec.locator("#plAudit")).to_contain_text("все 4")
    sec.locator("#plOwn summary").press("Space")
    with page.expect_download() as dl:
        sec.get_by_role("button", name="Скачать пример").press("Enter")
    file = out / "toy-export.json"
    dl.value.save_as(file)
    assert json.loads(file.read_bytes()) == json.loads(
        (root / "source/examples/release.json").read_bytes()
    )
    upload = sec.get_by_label("Файл с таблицами")
    upload.set_input_files(file)
    expect(sec.locator("#plStatus")).to_have_attribute("data-state", "ok")
    expect(at(0, 0)).to_have_attribute("aria-pressed", "true")
    custom = json.loads(file.read_bytes())
    custom["rows"] = [[str(i), i % 3, [0, i % 3, (i + 1) % 3]] for i in range(12)]

    def send(text):
        upload.set_input_files(
            {"name": "demo.json", "mimeType": "application/json", "buffer": text.encode()}
        )

    send(json.dumps(custom))
    expect(sec.locator("#plAudit")).to_contain_text("4 096")
    state()
    select.select_option("SNLI_test")
    state()
    select.select_option("own")
    expect(sec.locator("#plAudit")).to_contain_text("4 096")
    with page.expect_download() as own:
        sec.get_by_role("button", name="Скачать выбранные данные").press("Space")
    own.value.save_as(out / "custom-public.json")
    assert json.loads((out / "custom-public.json").read_bytes()) == custom
    values = {str((a, b)): at(a, b).inner_text() for a in range(3) for b in range(3)}
    (out / "custom-observed.json").write_text(json.dumps(values))
    snap("own")
    for invalid in (
        "[]",
        "{",
        json.dumps(dict(custom, reference=[0])),
        json.dumps(dict(custom, rows=custom["rows"] + [["13", 2, [0, 0, 0]]])),
        '{"classes":3,' + json.dumps(custom)[1:],
    ):
        send(invalid)
        expect(sec.locator("#plStatus")).to_have_attribute("data-state", "bad")
        expect(sec.locator("#plAudit")).to_contain_text("4 096")
    state()
    assert not problems, problems
    print(
        "PASS",
        width,
        "standalone" if single else "integrated",
        "68 plans, two limits, 4096 keys, import/export, link, keyboard, offline",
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
            for one in (False, True):
                check(browser, args.root.resolve(), width, one, args.snapshots)
        browser.close()
