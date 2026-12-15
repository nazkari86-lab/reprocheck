"""Keyboard, accessible names and independent verification of offline exports."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify import verify


def test_view(browser, root, snaps, width, single):
    page = browser.new_page(viewport=dict(width=width, height=1020), offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    path = root / ("weight/WEIGHT.html" if single else "OPEN.html")
    page.goto(path.as_uri())
    block = page.locator("#weight")

    def field(key):
        return block.locator("#rcWgt" + key)

    def snap(key):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert block.locator("input:visible,button:visible,select:visible").evaluate_all(
            "xs=>xs.every(x=>x.getBoundingClientRect().left>=0 && x.getBoundingClientRect().right<=innerWidth+1)"
        )
        assert not errors, errors
        block.screenshot(path=snaps / f"weight-{key}-{width}-{int(single)}.png")

    def export(key):
        with page.expect_download() as info:
            field(key).press("Enter")
        return json.loads(info.value.path().read_bytes())

    try:
        expect(field("Select")).to_have_accessible_name("Архив и судья")
        expect(field("Range")).to_have_accessible_name("Вес результата")
        expect(field("Ranking").locator("b").nth(3)).to_have_text("gpt-4.1")
        snap("start")
        field("Marks").locator("button").nth(1).press("Space")
        expect(field("Status")).to_contain_text("Равенство")
        expect(field("Exact")).to_contain_text("sqrt")
        snap("tie")
        field("Range").press("End")
        expect(field("Ranking").locator("b").nth(3)).to_have_text("gemini-2.5-flash")
        field("Example").press("Enter")
        expect(field("Ranking").locator("b")).to_have_text("B")
        snap("toy")
        field("Range").press("Home")
        expect(field("Ranking").locator("b")).to_have_text("A")
        field("Marks").locator("button").nth(1).press("Enter")
        expect(field("Status")).to_contain_text("делят")
        field("Robust").locator("summary").press("Enter")
        field("Proof").locator("summary").press("Enter")
        data = json.loads((root / "weight/results.json").read_bytes())["panels"]
        data["toy"] = json.loads((root / "weight/toy.json").read_bytes())["result"]
        assert field("Select").locator("option").count() == len(data)
        for j, (tag, r) in enumerate(data.items()):
            field("Select").select_option(tag)
            for i, e in enumerate(r["events"]):
                field("Marks").locator("button").nth(i).press("Enter")
                assert field("Ranking").locator("b").all_text_contents() == sum(e["at"], [])
                expect(field("Exact")).to_contain_text(e["weight"])
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if j % 4 == int(single) + 2 * (width == 1400):
                p, report, rev = [export(k) for k in ("Panel", "Report", "Reverse")]
                assert verify(p, report, rev)["shown"] == r["loss"]["count"]
                assert report["events"] == r["events"]
            if tag.startswith("gemini-2.5/hard"):
                expect(field("Cost")).to_contain_text("27")
            if tag.startswith("v0.1/gpt-4"):
                expect(field("Status")).to_contain_text("порядок")
                snap("missing")
        assert not errors, errors
        print("PASS", width, path.name, "all 10 cases, exports, ties, keyboard, labels", flush=True)
    finally:
        page.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--snapshots", type=Path, required=True)
    p.add_argument("--chromium", type=Path, required=True)
    args = p.parse_args()
    with sync_playwright() as api:
        b = api.chromium.launch(headless=True, executable_path=str(args.chromium))
        for width in (390, 1400):
            for single in (False, True):
                test_view(b, args.root, args.snapshots, width, single)
        b.close()
