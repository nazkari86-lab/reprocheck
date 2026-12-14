"""Exercise the self-contained file in Chromium without network access."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def inspect(browser, directory, width, snapshots):
    page = browser.new_page(viewport={"width": width, "height": 920}, offline=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on(
        "request",
        lambda request: errors.append(request.url) if not request.url.startswith("file:") else None,
    )
    page.goto((directory / "OPEN.html").as_uri())

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def button(label):
        page.get_by_role("button", name=label, exact=True).click()

    expect(page.locator("#status")).to_contain_text("Проверка пройдена")
    expect(page.locator("#upper")).to_have_text("0,0501179")
    fits()
    if snapshots:
        page.screenshot(path=snapshots / f"reader-{width}.png")
    reveal = page.get_by_role("slider", name="Открытые строки")
    reveal.focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#upper")).to_have_text("0,0491386")
    button("Только итоги")
    expect(page.locator("#upper")).to_have_text("0,0540679")
    button("Открыть пятую")
    expect(page.locator("#upper")).to_have_text("0,0491386")
    button("Подменить ответ")
    expect(page.locator("#status")).to_contain_text("Строки не соответствуют")
    button("Проверить оригинал")
    expect(page.locator("#status")).to_contain_text("Проверка пройдена")
    page.get_by_text("Проверить свои файлы ReproCheck").click()
    for name in ("anchor", "witness"):
        page.locator("#" + name).set_input_files(directory / "boolq" / (name + ".json"))
    pin = page.get_by_label("Доверенная сумма")
    pin.fill("0" * 64)
    button("Проверить два файла")
    expect(page.locator("#custom")).to_contain_text("не совпала")
    pin.fill(json.loads((directory / "boolq/anchor.json").read_text())["certificate_sha256"])
    button("Проверить два файла")
    expect(page.locator("#custom")).to_contain_text("Проверка пройдена")
    fits()
    items = page.get_by_role("combobox", name="Задание GSM8K")
    expect(page.locator("#matched tr").first).to_contain_text("5,600")
    expect(page.locator("#matched tr").first.locator("td").last).to_have_text("38")
    for idx in range(10):
        items.select_option(index=idx)
        expect(page.locator("#matched tr")).to_have_count(2)
        fits()
    items.select_option(index=1)
    chooser = page.get_by_role("combobox", name="Сравнения, в которых изменился вывод")
    expect(page.locator("#before")).to_have_text("p = 0,1480058")
    expect(page.locator("#after")).to_have_text("p = 0,0054863")
    page.locator("#trace").click()
    expect(page.locator("#numbers tbody tr")).to_have_count(9)
    for index in range(11):
        chooser.select_option(index=index)
        assert page.locator("#before").get_attribute("class") != page.locator(
            "#after"
        ).get_attribute("class")
        fits()
    chooser.select_option(index=0)
    if snapshots:
        page.locator("#scoring").screenshot(path=snapshots / f"numerals-{width}.png")
    tally = page.locator("#tally")
    expect(tally).to_have_text("11 из 1 326")
    button("Минимум правок")
    expect(tally).to_have_text("5 из 1 326")
    expect(page.locator("#scenario")).to_contain_text("24.")
    checkbox = page.get_by_role("checkbox", name="Засчитать 5600 в id7722")
    checkbox.focus()
    page.keyboard.press("Space")
    expect(checkbox).to_be_checked()
    button("Максимум изменений выводов")
    expect(tally).to_have_text("15 из 1 326")
    page.get_by_role("radio", name="Поправка Холма").check()
    button("Минимум правок")
    expect(tally).to_have_text("3 из 1 326")
    button("Максимум изменений выводов")
    expect(tally).to_have_text("14 из 1 326")
    button("Засчитать все")
    expect(tally).to_have_text("11 из 1 326")
    expect(page.locator("#scenario")).to_contain_text("8 из 10")
    fits()
    if snapshots:
        for sid in ("policies", "replica"):
            page.locator("#" + sid).screenshot(path=snapshots / f"{sid}-{width}.png")
    page.get_by_text("Какие пары изменились").click()
    page.get_by_text("Какие оценки достаточно уточнить").click()
    expect(page.locator("#changedList li")).to_have_count(11)
    fits()
    expect(page.locator("#conditional")).to_have_text("0,0478038")
    button("15 побед")
    expect(page.locator("#conditional")).to_have_text("0,0545090")
    page.get_by_role("slider", name="Добавить победы").press("End")
    expect(page.locator("#additional")).to_have_text("65 из 65")
    page.get_by_text("Условия и ограничения").click()
    fits()
    if snapshots:
        page.screenshot(path=snapshots / f"reader-full-{width}.png", full_page=True)
    assert not errors, errors
    print(
        width,
        "PASS offline, keyboard, p bounds, modified proof, wrong pin, valid files, missing rows, viewport, console",
    )
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--snapshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (390, 1400):
            inspect(browser, args.directory.resolve(), width, args.snapshots)
        browser.close()
