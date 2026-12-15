"""Offline browser exercises for all 20 judge / schedule combinations."""

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def exercise(browser, root, snaps, width, single):
    page = browser.new_page(viewport={"width": width, "height": 1000}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on(
        "request",
        lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None,
    )
    section = page.locator("#swap")
    path = root / ("swap/SWAP.html" if single else "OPEN.html")

    def get(k):
        return section.locator("#sw" + k)

    def snap(label):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert section.locator("button:visible,select:visible,input:visible").evaluate_all(
            "xs=>xs.every(x=>x.getBoundingClientRect().left>=0 && x.getBoundingClientRect().right<=innerWidth+1)"
        )
        assert not errors, errors
        section.screenshot(path=snaps / f"swap-{label}-{width}-{int(single)}.png")

    def export(label, name):
        with page.expect_download() as info:
            get(label).press("Enter")
        raw = info.value.path().read_bytes()
        dest = snaps / ("sw-" + name + ".json")
        if dest.exists():
            assert dest.read_bytes() == raw
        dest.write_bytes(raw)
        return json.loads(raw)

    try:
        page.goto(path.as_uri())
        expect(get("Judge")).to_have_accessible_name("ИИ-судья")
        expect(get("Policy")).to_have_accessible_name("Очередь запросов")
        expect(get("Step")).to_have_accessible_name("Открыто повторных оценок")
        assert get("Step").input_value() == "4945"
        snap("complete")
        get("Export").locator("summary").press("Enter")
        assert len(export("First", "panel")["first"]) == 68
        assert len(export("All", "reverse")["second"]) == 68
        assert len(export("Log", "session")["replies"]) == 4945
        get("Step").press("ArrowLeft")
        assert len(export("Log", "partial")["replies"]) == 4944
        get("Export").locator("summary").press("Enter")
        expect(get("Status")).to_contain_text("может измениться")
        snap("partial")
        get("Finish").press("Space")
        get("Missing").locator("summary").press("Enter")
        get("Alt").press("Enter")
        expect(get("Alt")).to_have_attribute("aria-pressed", "true")
        expect(get("Change")).to_contain_text("уверенное поражение")
        get("Detail").locator("summary").press("Enter")
        snap("bars")
        assert get("Judge").locator("option").count() == 5
        results = json.loads((root / "swap/results.json").read_bytes())["judges"]
        for j, (judge, v) in enumerate(sorted(results.items())):
            get("Judge").select_option(judge)
            for policy in ["sided", "loss", "neutral", "peers"]:
                get("Policy").select_option(policy)
                total = v["main"]["costs"][policy]
                assert int(get("Step").input_value()) == total
                expect(get("Status")).to_contain_text("Порядок доказан")
                assert get("Rows").locator("b").all_text_contents() == sum(v["main"]["tiers"], [])
                # Spread the 20 downloads over the four tested browser contexts.
                if (
                    policy
                    == {
                        (390, False): "sided",
                        (390, True): "loss",
                        (1400, False): "neutral",
                        (1400, True): "peers",
                    }[width, single]
                ):
                    get("Export").locator("summary").press("Enter")
                    export("Log", f"case-{j}-{policy}")
                    get("Export").locator("summary").press("Enter")
                get("Back").press("Enter")
                assert int(get("Step").input_value()) == total - 1
                expect(get("Status")).to_contain_text("может измениться")
                get("Step").press("Home")
                assert get("Step").input_value() == "0"
                get("Step").press("End")
                expect(get("Status")).to_contain_text("Порядок доказан")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        print(
            "PASS", width, path.name, "20 cases, exports, witness, keyboard and labels", flush=True
        )
    finally:
        page.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--snapshots", type=Path, required=True)
    p.add_argument("--chromium", type=Path, required=True)
    args = p.parse_args()
    with sync_playwright() as w:
        b = w.chromium.launch(headless=True, executable_path=str(args.chromium))
        for width in (390, 1400):
            for single in (False, True):
                exercise(b, args.root, args.snapshots, width, single)
        b.close()
