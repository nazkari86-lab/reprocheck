"""Run the standalone verifier and integrated offline application in Chromium."""

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def inspect(browser, root, width, one, snapshots):
    page = browser.new_page(viewport={"width": width, "height": 915}, offline=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on(
        "request", lambda req: errors.append(req.url) if not req.url.startswith("file:") else None
    )
    folder = root / "sealed-example"
    page.goto((folder / "VERIFY.html" if one else root / "OPEN.html").as_uri())
    section = page.locator("#sealed")

    def check(id, state):
        v = page.locator("#sr" + id)
        try:
            expect(v).to_have_attribute("data-state", state, timeout=25000)
        except AssertionError:
            print(v.inner_text(), errors, flush=True)
            raise
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def snap(name):
        if snapshots:
            section.screenshot(path=snapshots / f"{name}-{width}.png")

    expect(section.locator("#srList li")).to_have_count(5)
    submit = section.get_by_role("button", name="Проверить рейтинг", exact=True)
    pins = json.loads((folder / "pins.json").read_bytes())
    centers = json.loads((root / "source/benchmarks/sealed_rank/centers.json").read_bytes())
    panels = ["human-4070"] if one else ["human-4070", *[n for n in pins if n != "human-4070"]]
    for name in panels:
        if not one:
            section.get_by_role("combobox", name="Панель моделей").select_option(name)
        expect(section.locator("#srPin")).to_have_text(pins[name])
        if not one and name == "human-4070":
            page.screenshot(path=snapshots / f"sealed-{width}.png")
        submit.press("Enter")
        check("Result", "ok")
        v = centers[name]
        slide = section.get_by_role("slider", name="Сколько ответов задать")
        expect(slide).to_have_value(str(v["lower"]))
        check("Outcome", "ok")
        if name == "human-4070":
            snap("proof-single" if one else "proof")
        slide.press("End")
        check("Outcome", "bad" if v["obstruction"] else "ok")
        if v["obstruction"]:
            a, b, _ = v["obstruction"]["claim"]
            models = json.loads((folder / name / "panel.json").read_bytes())["models"]
            expect(section.locator("#srOutcome")).to_contain_text(
                models[a] + " против " + models[b]
            )
        slide.press("Home")
        expect(slide).to_have_value("0")
        section.locator("#srReset").press("Enter")
        section.locator("#srNext").press("Space")
        check("Outcome", "bad" if v["obstruction"] else "ok")
        section.locator("#srManual summary").first.press("Enter")
        check("Trial", "ok")
        section.locator("#srFill").press("Enter")
        check("Trial", "bad" if v["obstruction"] else "ok")
        section.locator("#srClear").press("Space")
        check("Trial", "ok")
        g = section.locator("#srChoices")
        fields = g.get_by_role("combobox")
        expect(fields).to_have_count(len(v["center"]))
        trial = g.evaluate("""el=>{
            const inputs=Array.from(el.querySelectorAll('select'));
            const values=[];
            for(const s of inputs){
                for(const option of Array.from(s.options).slice(1)){
                    s.value=option.value;
                    s.dispatchEvent(new Event("change"));
                    if(document.getElementById('srTrial').dataset.state!=='ok') throw Error("uncovered class");
                }
                values.push(Array.from(s.options).slice(1).map(t=>Number(t.value)));
                s.value='';
            }
            inputs[0].dispatchEvent(new Event('change'));
            return values;
        }""")
        public = json.loads((folder / name / "panel.json").read_bytes())
        assert trial == [
            [c for c in range(public["classes"]) if c != row[1]] for row in public["rows"]
        ]
        fields.first.select_option(index=1)
        check("Trial", "ok")
        section.locator("#srExample summary").press("Enter")
        witness = json.loads(section.locator("#srVector").text_content())["center"]
        assert witness[0] == trial[0][0]
        if not one and name == "human-4070":
            snap("custom")
        section.locator("#srManual summary").first.press("Space")
        section.get_by_role("button", name="Поменять 1-е и 2-е места").press("Space")
        check("Result", "idle")
        submit.press("Enter")
        check("Result", "bad")
        if not one and name == "human-4070":
            snap("rejected")
        section.get_by_role("button", name="Вернуть два места").click()
        check("Result", "idle")
        assert not errors, errors
    print(
        width,
        "PASS",
        "single" if one else "integrated",
        len(panels),
        "accepted and swapped, radius endpoints, keyboard",
        flush=True,
    )

    section.locator("#srOwn summary").press("Enter")
    verify = section.get_by_role("button", name="Проверить три файла")
    verify.press("Enter")
    check("External", "bad")
    count = 0
    for name in pins if not one and width == 1400 else ["human-4070"]:
        path = folder / name
        section.get_by_label("Панель · panel.json").set_input_files(path / "panel.json")
        section.get_by_label("Фиксация · anchor.json").set_input_files(path / "anchor.json")
        section.get_by_label("Ожидаемая контрольная сумма SHA-256").fill(pins[name])
        top = section.get_by_label("Число мест", exact=True)
        report = section.get_by_label("Доказательство порядка", exact=True)
        for k in [1, 10, 5] if width == 1400 and not one else [5]:
            for mode in ["direct", "pruned"] if width == 1400 and not one else ["pruned"]:
                top.fill(str(k))
                report.set_input_files(path / f"{mode}-{k}.json")
                verify.click()
                check("External", "ok")
                count += 1
    top.fill("4")
    verify.click()
    check("External", "bad")
    top.fill("5")
    section.locator("#srExpected").fill("0" * 64)
    verify.click()
    check("External", "bad")
    section.locator("#srExpected").fill(pins[name])
    report.set_input_files({"name": "broken.json", "mimeType": "application/json", "buffer": b"{}"})
    verify.click()
    check("External", "bad")
    if not one:
        snap("input-error")
    assert not errors, errors
    print(
        width, "PASS", count, "uploaded certificates, wrong k, pin and report, offline", flush=True
    )
    page.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--snapshots", type=Path, required=True)
    ap.add_argument("--chromium")
    args = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (390, 1400):
            for one in (False, True):
                inspect(browser, args.root.resolve(), width, one, args.snapshots)
        browser.close()
