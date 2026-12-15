"""Offline behavior, round trips and responsive layout for both readers."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def exercise(browser, root, folder, width, single):
    page = browser.new_page(viewport={"width": width, "height": 980}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    sec = page.locator("#adaptive")

    def get(k):
        return sec.locator("#ar" + k)

    def check():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert sec.locator("button:visible, select:visible, input:visible").evaluate_all(
            "xs=>xs.every(x=>x.getBoundingClientRect().right<=innerWidth+1 && x.getBoundingClientRect().left>=0)"
        )
        assert not errors, errors

    def snap(k):
        sec.screenshot(path=folder / f"review-{k}-{width}-{int(single)}.png")
        check()

    def save(k, label):
        with page.expect_download() as info:
            get(k).press("Enter")
        raw = info.value.path().read_bytes()
        (folder / ("browser-" + label + ".json")).write_bytes(raw)
        return raw

    def submit(raw):
        get("Load").set_input_files(
            dict(name="decisions.json", mimeType="application/json", buffer=raw)
        )

    def finish(button):
        count = 0
        while get("Keep").is_visible():
            get(button or ["Keep", "Apply"][count % 2]).press("Space")
            count += 1
            assert count <= 21
        expect(get("Count")).to_have_text("630 из 630")
        expect(get("Title")).to_be_focused()
        check()
        return count

    try:
        path = root / ("review/REVIEW.html" if single else "OPEN.html")
        page.goto(path.as_uri())
        check()
        expect(get("Count")).to_have_text("625 из 630")
        expect(get("Keep")).to_have_accessible_name("Оставить ключ")
        expect(get("Mode")).to_have_accessible_name("Порядок проверки")
        expect(get("Rate")).to_have_accessible_name("Шанс принятия")
        expect(get("Undo")).to_be_disabled()
        snap("start")
        first = get("Title").inner_text()
        get("Keep").press("Enter")
        expect(get("Title")).not_to_have_text(first)
        get("Undo").press("Space")
        expect(get("Title")).to_have_text(first)
        get("Keep").click()
        get("Log").locator("summary").press("Enter")
        saved = save("Save", "one")
        save("DataFile", "primary")
        get("Reset").press("Enter")
        submit(saved)
        expect(get("Status")).to_contain_text("восстановлена")
        for bad in [
            b"{}",
            saved.replace(b"false", b"0"),
            saved.replace(b'"decisions":', b'"decisions":[],"decisions":'),
            saved.replace(b'"percent":50', b'"percent":27'),
            saved.replace(b'"panel_sha256":"', b'"panel_sha256":"z'),
        ]:
            submit(bad)
            expect(get("Status")).to_contain_text("отклонён")
            expect(get("Paid")).to_contain_text("— 1.")
        get("Panel").select_option("history")
        expect(get("Count")).to_have_text("629 из 630")
        assert finish("Apply") == 5
        save("Save", "history-end")
        save("Proof", "history-proof")
        expect(get("Small")).to_contain_text("истории — 3.")
        save("DataFile", "history")
        get("Panel").select_option("primary")
        expect(get("Paid")).to_contain_text("— 1.")
        assert finish("Keep") == 13
        save("Save", "end")
        save("Proof", "proof")
        expect(get("Small")).to_contain_text("истории — 9.")
        get("Undo").press("Space")
        expect(get("Keep")).to_be_visible()
        get("Reset").press("Space")
        assert finish("Apply") == 11
        get("Mode").select_option("priority")
        get("Rate").select_option("25%")
        finish(None)
        save("Save", "priority")
        save("Proof", "priority-proof")
        get("Mode").select_option("minimax")
        get("Rate").select_option("75%")
        finish(None)
        get("Theory").locator("summary").press("Enter")
        expect(get("Bars")).to_contain_text("Для худшего случая")
        get("External").locator("summary").press("Enter")
        expect(get("Range")).to_contain_text("Выигрыш сохраняется всегда")
        expect(get("Trace").locator("span")).to_have_count(11)
        snap("end")
        total = 0
        for tag in ("SNLI_test", "SNLI_dev", "MNLI_test", "MNLI_dev"):
            get("Corpus").select_option(tag)
            total += get("Batch").evaluate("""s=>{
              for(let i=0;i<s.options.length;i++){s.selectedIndex=i;s.dispatchEvent(new Event("change"));}
              return s.options.length;
            }""")
            check()
        assert total == 344
        page.reload()
        expect(get("Undo")).to_be_disabled()
        check()
        print(
            "PASS",
            width,
            path.name,
            "offline, replay, tamper checks, 344 traces, all 3 policies, keyboard",
            flush=True,
        )
    finally:
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--chromium", type=Path, required=True)
    args = parser.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(args.chromium), headless=True)
        for width in (390, 1400):
            for single in (False, True):
                exercise(b, args.root, args.snapshots, width, single)
        b.close()
