"""Offline local browser acceptance tests for the public gap explorer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(browser, folder, out, width, single):
    page = browser.new_page(viewport=dict(width=width, height=950), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    page.goto((folder / ("gap/GAP.html" if single else "OPEN.html")).as_uri())
    sec = page.locator("#gap")

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if not single:
            sec.screenshot(path=out / f"gp-{name}-{width}.png")

    try:
        picker = sec.get_by_role("combobox", name="Тест", exact=True)
        assert picker.input_value() == "3913/6/0" and picker.locator("option").count() == 346
        expect(page.locator("#gpMessage")).to_have_attribute("data-state", "ok", timeout=5000)
        expect(page.locator("#gpMessage")).to_have_attribute("data-ok", "0")
        assert page.locator("#gpDirect").inner_text() == "×4"
        assert page.locator("#gpOptimal").inner_text() == "×1,25"
        shot("entry")
        proof = sec.locator("#gpProof")
        check = sec.get_by_role("button", name="Проверить квитанцию", exact=True)
        check.press("Enter")
        expect(proof).to_contain_text("судья воздержался")
        expect(check).to_be_focused()
        sec.get_by_role("button", name="Подменить решение").press("Space")
        expect(proof).to_contain_text("Подмена отклонена. По одним прогнозам оба ответа возможны.")
        shot("flip")
        sec.locator("#gpList summary").press("Enter")
        sec.get_by_role("button", name="Убрать один отказ").press("Space")
        status = sec.locator("#gpBatchResult")
        expect(status).to_contain_text("Осталось 345")
        run = sec.get_by_role("button", name="Проверить все 346")
        run.press("Enter")
        sec.get_by_role("button", name="Остановить", exact=True).press("Enter")
        expect(status).to_contain_text("остановлена")
        if (single and width == 390) or (not single and width == 1400):
            run.press("Enter")
            expect(status).to_contain_text("Подтверждений — 249, отказов — 97.", timeout=100000)
        shot("batch")
        sec.locator("#gpList summary").press("Space")
        sec.locator("#gpImport summary").press("Enter")
        with page.expect_download() as sample:
            sec.get_by_role("button", name="Скачать пример", exact=True).click()
        packet = json.loads(sample.value.path().read_bytes())
        assert len(packet) == 4 and sha256(packet[1].encode()).hexdigest() == packet[2]
        assert set(json.loads(packet[1])) == {
            "schema",
            "slot",
            "panel_sha256",
            "gap_mask",
            "cells",
            "binary",
        }
        upload = sec.get_by_label("Файл проверки", exact=True)
        pin = sec.get_by_label("Сохранённый отпечаток SHA-256", exact=True)
        external = sec.locator("#gpExternal")
        submit = sec.locator("#gpInspect")
        submit.press("Enter")
        expect(external).to_contain_text("Выберите файл")
        upload.set_input_files(sample.value.path())
        pin.fill("0" * 64)
        submit.press("Space")
        expect(external).to_have_attribute("data-state", "error")
        pin.fill(packet[2])
        submit.press("Enter")
        expect(external).to_have_attribute("data-state", "ok")
        shot("import")
        packet[3] = packet[3].replace("false", "true")
        upload.set_input_files(
            dict(
                name="changed.json", mimeType="application/json", buffer=json.dumps(packet).encode()
            )
        )
        submit.press("Enter")
        expect(external).to_contain_text("отклонена")
        sec.locator("#gpImport summary").press("Space")
        yes_id = page.evaluate(
            "JSON.parse(atob(document.getElementById('gpPackets').textContent)).map(e=>[JSON.parse(e[1]).slot,JSON.parse(e[3]).certified]).find(p=>p[1])[0]"
        )
        picker.select_option(yes_id)
        expect(proof).to_be_empty()
        check.press("Enter")
        expect(proof).to_contain_text("разрыв от двух баллов подтверждён")
        picker.select_option("3913/6/0")
        btn = sec.get_by_role("button", name="Разрыв 2, подтверждение", exact=True)
        btn.press("Enter")
        expect(btn).to_be_focused()
        expect(page.locator("#gpLabel")).to_have_text("Сценарий")
        expect(page.locator("#gpMessage")).to_have_attribute("data-ok", "1")
        page.locator("#gpReset").press("Space")
        expect(page.locator("#gpLabel")).to_have_text("Из архива")
        r = sec.get_by_role("radio", name="1", exact=True)
        r.press("ArrowRight")
        expect(sec.get_by_role("radio", name="2", exact=True)).to_be_checked()
        assert page.locator("#gpOptimal").inner_text() == "×1"
        page.locator("#gpNext").press("Enter")
        assert picker.input_value() != "3913/6/0"
        sec.get_by_role("radio", name="0", exact=True).press("Space")
        picker.select_option("3918/4/0")
        assert page.locator("#gpChoices button").count() == 5
        assert page.locator("#gpChoices button[aria-pressed=true]").get_attribute("value") == "5"
        widest = page.evaluate(
            "Object.entries(JSON.parse(atob(document.getElementById('gpData').textContent)).panels).find(([key,v])=>v[1]===32)[0]"
        )
        picker.select_option(widest)
        assert page.locator("#gpChoices button").count() == 17
        shot("wide")
        page.locator("#gpLogic summary").press("Enter")
        page.locator("#gpToy").press("Enter")
        expect(picker).to_be_focused()
        expect(r).to_be_checked()
        expect(page.locator("#gpDirect")).to_have_text("×4")
        page.locator("#gpLogic summary").press("Space")
        page.locator("#gpStudy summary").press("Enter")
        sec.get_by_role("button", name="Проверить все правила").press("Enter")
        expect(page.locator("#gpReplay")).to_have_attribute("data-state", "ok", timeout=20000)
        assert page.locator("#gpChart b").all_inner_texts() == ["74", "243", "249", "294"]
        shot("replay")
        page.locator("#gpStudy summary").press("Space")
        page.locator("#gpTry summary").press("Enter")
        build = sec.get_by_role("button", name="Рассчитать правило")
        build.press("Enter")
        expect(page.locator("#gpPrivate")).to_be_hidden()
        x = sec.get_by_label("Прогнозы A", exact=True)
        y = sec.get_by_label("Прогнозы B", exact=True)
        x.fill("0" * 33)
        y.fill("1" * 33)
        build.press("Enter")
        expect(page.locator("#gpPlan")).to_contain_text("больше 32")
        sec.get_by_role("button", name="Заполнить пример").press("Space")
        build.press("Enter")
        expect(page.locator("#gpPlan")).to_contain_text("3, 7")
        with page.expect_download() as item:
            sec.get_by_role("button", name="Скачать прогнозы").click()
        panel = item.value.path().read_bytes()
        assert set(json.loads(panel)) == {"models", "rows"}
        key = sec.get_by_label("Правильные ответы", exact=True)
        box = key.bounding_box()
        assert box and box["width"] >= 255 and box["height"] >= 38
        issue = sec.get_by_role("button", name="Выпустить сообщение")
        key.fill("1")
        issue.press("Space")
        expect(page.locator("#gpIssued")).to_contain_text("Проверьте длину")
        expect(key).to_have_value("")
        key.fill("000000000000" if single else "001011101100")
        issue.press("Space")
        expect(issue).to_be_disabled()
        expect(key).to_have_value("")
        with page.expect_download() as download:
            sec.get_by_role("button", name="Скачать квитанцию").click()
        report = json.loads(download.value.path().read_bytes())
        assert report == dict(
            schema="reprocheck.gap.v1",
            panel_sha256=sha256(panel).hexdigest(),
            known=1,
            min_gap=2,
            odds_factor="5/4",
            certified=not single,
        )
        if width == 1400:
            item.value.save_as(out / "gp-panel.json")
            download.value.save_as(out / ("gp-false.json" if single else "gp-true.json"))
        shot("custom")
        assert not errors, errors
        print(
            "PASS",
            width,
            "single" if single else "integrated",
            "99 rules, 346 panels, 3 settings, keyboard, offline, local receipt, pinned Wasm, swap, omission, file import",
            "full batch"
            if (single and width == 390) or (not single and width == 1400)
            else "stop control",
            flush=True,
        )
    except Exception:
        print(errors, page.locator("#gpReplay").inner_text(), flush=True)
        page.screenshot(path=out / f"gp-fail-{width}.png")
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
