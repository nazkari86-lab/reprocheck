"""Exercise the self-contained file in Chromium without network access."""

import argparse
import csv
import json
from fractions import Fraction
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def keys_check(page, directory, width, snapshots):
    ui = page.locator("#keys")
    choose = ui.get_by_role("combobox", name="Набор данных")
    reveal = ui.get_by_role("button", name="Открыть один ответ")
    undo = ui.get_by_role("button", name="Сбросить", exact=True)
    grid = ui.locator("#ksGrid")
    expect(choose).to_have_value("human-4070")
    expect(ui.locator("#ksStats")).to_have_text("0 из 54")
    expect(grid.locator("button")).to_have_count(54)
    if snapshots:
        page.screenshot(path=snapshots / f"keys-{width}.png")
    row = grid.get_by_role("button", name="№3231 · неизвестно")
    row.press("ArrowLeft")
    expect(row).to_have_attribute("aria-pressed", "false")
    grid.locator("button[aria-pressed=true]").press("ArrowRight")
    expect(row).to_be_focused()
    reveal.press("Enter")
    expect(undo).to_be_focused()
    expect(ui.locator("#ksStats")).to_have_text("54 из 54")
    expect(grid.locator(".new")).to_have_count(53)
    if snapshots:
        ui.screenshot(path=snapshots / f"joint-{width}.png")
    ui.get_by_role("button", name="Связанные пары", exact=True).press("Space")
    expect(ui.locator("#ksStats")).to_have_text("2 из 54")
    expect(ui.locator("#ksRelation")).to_contain_text("№3231 и №4740")
    expect(grid.locator(".new")).to_have_count(1)
    expect(ui.locator("#ksWorlds")).to_have_attribute("data-count", str(2**50))
    if snapshots:
        ui.screenshot(path=snapshots / f"local-{width}.png")
    undo.press("Enter")
    expect(reveal).to_be_focused()
    ui.locator("summary").first.press("Space")
    expect(ui.locator("#ksRanks li")).to_have_count(5)
    expect(ui.locator("#ksGap")).to_contain_text("сравнений — 385")
    ui.locator("summary").first.press("Enter")
    data = json.loads((directory / "source/benchmarks/key_sets/one.json").read_bytes())
    intersections = json.loads(
        (directory / "source/benchmarks/key_sets/composition.json").read_bytes()
    )
    methods = probes = merges = 0
    votes = json.loads((directory / "source/benchmarks/key_sets/votes.json").read_bytes())
    bars = ui.locator(".ksBar")
    ui.locator("#ksVotes summary").press("Enter")
    expect(ui.locator("#ksVotes details p").first).to_be_visible()
    ui.locator("#ksVotes summary").press("Space")
    combo = ui.get_by_role("combobox", name="Сопоставить два способа проверки")
    bundle = ui.locator("#ksBundle")
    summary = ui.locator("#ksCombined summary")
    summary.press("Enter")
    for panel, cases in data.items():
        choose.select_option(panel)
        expect(combo).to_have_value("joint+linked")
        expect(bundle).to_have_text(
            f"Вместе определено {grid.locator('button').count()} из {grid.locator('button').count()} ответов. Подходит ровно один ключ."
        )
        if snapshots and panel == "human-4070":
            ui.screenshot(path=snapshots / f"merge-{width}.png")
        table = intersections[panel]["intersections"]
        for pair in combo.locator("option").evaluate_all("os=>os.map(o=>o.value)"):
            combo.select_option(pair)
            expected = table["+".join(sorted(pair.split("+")))]
            expect(bundle).to_have_attribute("data-worlds", expected["worlds"])
            expect(bundle).to_have_attribute("data-fixed", str(expected["fixed"]))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            merges += 1
        for method, case in cases.items():
            choose.select_option(panel)
            button = ui.locator("#ks" + method.title())
            button.press("Space")
            expect(button).to_have_attribute("aria-pressed", "true")
            expect(ui.locator("#ksWorlds")).to_have_attribute("data-count", case["worlds"])
            expect(ui.locator("#ksStats")).to_have_attribute("data-count", str(len(case["fixed"])))
            expect(ui.locator("#ksStatus")).to_contain_text("подтверждён")
            predictions = votes[panel][method]
            numbers = [
                predictions["uniform_hits"],
                votes[panel]["unrestricted"]["expected_hits"],
                predictions["expected_hits"],
            ]
            observed = bars.evaluate_all("rows=>rows.map(r=>Number(r.dataset.hits))")
            assert all(
                abs(float(Fraction(wanted)) - got) < 1e-10
                for wanted, got in zip(numbers, observed, strict=True)
            )
            result = ui.evaluate("""section=>{
              const get=id=>section.querySelector("#ks"+id);
              const questions=Array.from(get("Grid").children);
              let most=-1, n=0;
              for(const b of questions) {
                if(b.getAttribute("aria-disabled")==="true") continue;
                b.click();
                get("Reveal").click();
                if(get("Grid").querySelectorAll(".selected").length!==1) throw Error("missing probe");
                most=Math.max(most,get("Grid").querySelectorAll(".new").length);
                n++;
                get("Undo").click();
              }
              return [most,n];
            }""")
            assert result[0] == case["observed"]["others"]
            assert result[1] + len(case["fixed"]) == grid.locator("button").count()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            methods += 1
            probes += result[1]
    summary.press("Space")
    assert merges == 40
    print(width, "PASS vote comparisons", methods * 3, flush=True)
    print(width, "PASS publication pairs", merges, flush=True)
    choose.select_option("human-4070")
    print(width, "PASS public keys", methods, "cases", probes, "openings", flush=True)


def repair_check(page, directory, width, snapshots):
    section = page.locator("#repair")
    choose = section.get_by_role("combobox", name="Данные и правило исправления")
    top = section.get_by_role("combobox", name="Какую часть рейтинга доказать")
    grade = section.get_by_role("combobox", name="Какую оценку скрыть")
    hide = section.get_by_role("button", name="Скрыть один балл")
    show = section.get_by_role("button", name="Вернуть балл")
    verdict = section.locator("#rkVerdict")
    info = section.locator("#rkNote")
    report = json.loads((directory / "source/benchmarks/rekey/report.json").read_bytes())
    expect(info).to_contain_text("Gemini 1.5 Pro 002 опережает DeepSeek V3 на 2")
    if snapshots:
        page.screenshot(path=snapshots / f"home-{width}.png")
    section.get_by_role("button", name="Удалить", exact=True).press("Space")
    expect(info).to_contain_text("DeepSeek V3 опережает Gemini 1.5 Pro 002 на 3")
    expect(section.locator("#rkDrop")).to_have_attribute("aria-pressed", "true")
    section.get_by_role("button", name="Старые ключи").press("Enter")
    expect(info).to_contain_text("на 5 ответов.")
    expect(section.locator("#rkLimit")).to_contain_text(
        "DeepSeek V3 получает ещё 46, а Gemini 1.5 Pro 002 — ещё 51."
    )
    section.get_by_role("button", name="Исправить", exact=True).press("Enter")
    hide.press("Enter")
    expect(show).to_be_focused()
    expect(section.locator("#rkWitness")).to_contain_text("изменить только эту оценку")
    if snapshots:
        section.screenshot(path=snapshots / f"one-cell-{width}.png")
    show.press("Space")
    expect(hide).to_be_focused()
    section.locator("#rkHow summary").press("Enter")
    expect(section.locator("#rkHow")).to_contain_text("MMLU-Redux")
    section.locator("#rkHow summary").press("Space")
    checked = 0
    for key, trial in report.items():
        name, k = key.rsplit("-", 1)
        choose.select_option(name)
        top.select_option(k)
        count = trial["minimum"]
        expect(section.locator("#rkList .entry")).to_have_count(
            sum(map(len, trial["order"]["corrected"]))
        )
        assert (
            section.locator("#rkCost").inner_text().replace("\xa0", "")
            == f"{count} из {trial['all']}"
        )
        if count:
            expect(grade).to_be_visible()
            expect(verdict).to_contain_text("доказан")
            hide.press("Space")
            # Test every omitted cell in-page, including the single-bit restoration.
            done = grade.evaluate("""s=>{
              let n=0;
              for (let i=0;i<s.options.length;i++){
                s.selectedIndex=i;
                s.dispatchEvent(new Event("change"));
                if (!document.getElementById("rkWitness").textContent.includes(s.options[i].textContent.split(" · ")[0]+" ")) throw Error("unmatched edited row");
                n++;
              }
              return n;
            }""")
            assert done == count
            checked += done
            expect(verdict).to_contain_text("два рейтинга")
            show.press("Enter")
        else:
            expect(verdict).to_contain_text("Победитель уже известен")
            expect(grade).to_have_count(0)
        if trial["public"] < count:
            section.locator("#rkGap summary").press("Enter")
            extra = section.get_by_role("button", name="Открыть ещё 11 оценок")
            extra.press("Enter")
            expect(grade).to_be_disabled()
            expect(section.locator("#rkWitness")).to_contain_text(f"данным — {count}.")
            if snapshots and name == "redux":
                section.screenshot(path=snapshots / f"extra-{width}.png")
            section.get_by_role("button", name="Скрыть дополнительные оценки").press("Enter")
            expect(grade).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    choose.select_option("redux")
    top.select_option("5")
    print(width, "PASS rekey", len(report), "orders, one-cell witnesses", checked, flush=True)


def live_check(page, directory, width, snapshots):
    ui = page.locator("#live")
    slider = ui.get_by_role("slider", name="Шаг проверки")
    group = ui.get_by_role("combobox", name="Модели HELM")
    places = ui.get_by_role("combobox", name="Первые места")
    policy = ui.get_by_role("combobox", name="Что исключать")

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    expect(slider).to_have_value("130")
    expect(ui.locator("#lvOther")).to_contain_text("Другой допустимый результат")
    expect(ui.locator("#lvTitle")).to_contain_text("Возможны разные")
    if snapshots:
        ui.screenshot(path=snapshots / f"live-{width}.png")
    ui.get_by_role("button", name="Проверить ещё одну").press("Enter")
    expect(ui.locator("#lvTitle")).to_have_text("Порядок доказан")
    expect(ui.locator("#lvNext")).to_be_disabled()
    if snapshots:
        ui.screenshot(path=snapshots / f"decided-{width}.png")
    ui.get_by_role("button", name="К началу", exact=True).press("Space")
    expect(slider).to_have_value("0")
    slider.press("ArrowRight")
    expect(slider).to_have_value("1")
    expect(ui.locator("#lvEvent")).to_contain_text("№440")
    ui.get_by_role("button", name="За шаг до ответа").click()
    expect(slider).to_have_value("130")
    ui.locator("#lvFlip summary").press("Enter")
    expect(ui.locator("#lvSwitch")).to_contain_text("942 и 940")
    expect(ui.locator("#lvSwitch")).to_contain_text("885 и 886")
    expect(ui.locator("#lvBeforeAfter .line")).to_have_count(10)
    fits()
    if snapshots:
        ui.locator("#lvFlip").screenshot(path=snapshots / f"change-{width}.png")
    ui.locator("#lvFlip summary").press("Space")
    ui.locator("#lvTrim summary").press("Enter")
    ui.locator("#lvTrial summary").press("Enter")
    n = 0
    for cohort, mode, amounts in [
        ("initial", "unchanged", [32, 368, 654]),
        ("initial", "present", [32, 368, 653]),
        ("later", "present", [87, 131, 227]),
        ("later", "unchanged", [87, 131, 229]),
    ]:
        group.select_option(cohort)
        policy.select_option(mode)
        for k, count in zip([1, 5, 10], amounts):
            places.select_option(str(k))
            expect(slider).to_have_value(str(count - 1))
            expect(ui.locator("#lvTitle")).to_have_text("Возможны разные результаты")
            expect(ui.locator("#lvChart .row")).to_have_count(6)
            ui.get_by_role("button", name="Проверить сокращённый набор").press("Space")
            expect(ui.locator("#lvProof")).to_contain_text("Порядок подтверждён")
            if k == 5:
                expect(ui.locator("#lvProof")).to_contain_text(
                    "348" if cohort == "initial" else "123"
                )
            if cohort == "initial" and k == 10:
                expect(ui.locator("#lvResult")).to_contain_text("выгоднее")
            if width == 1400:
                n += slider.evaluate("""s=>{
                  for(let i=0;i<=Number(s.max);i++) {
                    s.value=i;
                    s.dispatchEvent(new Event("input"));
                    if(document.getElementById("lvNext").disabled!==(i===Number(s.max))) throw Error("stop");
                  }
                  return Number(s.max)+1;
                }""")
            slider.press("End")
            expect(ui.locator("#lvTitle")).to_have_text("Порядок доказан")
            fits()
    places.select_option("5")
    if snapshots:
        ui.locator("#lvTrial").screenshot(path=snapshots / f"prices-{width}.png")
    ui.locator("#lvTrial summary").press("Space")
    ui.locator("#lvTrim summary").press("Space")
    ui.locator("#lvReview summary").press("Enter")
    scores = ui.get_by_label("Таблица баллов")
    prior = ui.get_by_label("Принятые решения")
    read = ui.get_by_role("button", name="Открыть таблицу")
    upload = ui.locator("#lvUpload")
    scores.set_input_files(directory / "live-example/later.csv")
    read.press("Enter")
    expect(ui.locator("#lvAsk")).to_contain_text("item_id 439.")
    ui.get_by_role("button", name="Оставить", exact=True).press("Enter")
    expect(upload).to_contain_text("1 из 1000")
    ui.get_by_role("button", name="Отменить шаг").press("Enter")
    expect(upload).to_contain_text("0 из 1000")
    ui.get_by_role("button", name="Исключить", exact=True).press("Space")
    expect(upload).to_contain_text("1 из 1000")
    with page.expect_download() as dl:
        ui.get_by_role("button", name="Скачать решения").click()
    file = dl.value.path()
    assert list(csv.reader(file.read_text().splitlines())) == [["item_id", "exclude"], ["439", "1"]]
    prior.set_input_files(file)
    read.click()
    expect(upload).to_contain_text("1 из 1000")
    prior.set_input_files(
        dict(name="wrong.csv", mimeType="text/csv", buffer=b"item_id,exclude\n439,1\n439,0\n")
    )
    read.click()
    expect(upload).to_contain_text("повтор")
    expect(ui.locator("#lvButtons")).to_be_hidden()
    prior.set_input_files(directory / "live-example/later-labels.csv")
    read.click()
    expect(upload).to_contain_text("Порядок доказан")
    expect(ui.locator("#lvKeep")).to_be_disabled()
    for name, count in (("before", 130), ("steps", 131), ("proof", 123)):
        prior.set_input_files(directory / f"live-example/later-{name}.csv")
        read.click()
        expect(upload).to_contain_text(f"{count} из 1000")
        if name == "before":
            expect(ui.locator("#lvAsk")).to_contain_text("item_id 27.")
            ui.get_by_role("button", name="Оставить", exact=True).press("Enter")
        expect(upload).to_contain_text("Порядок доказан")
        expect(ui.locator("#lvNames")).to_contain_text("deepseek-v3")
    fits()
    prior.set_input_files(directory / "source/examples/partial-flags.csv")
    scores.set_input_files(directory / "source/examples/batches.csv")
    ui.get_by_role("spinbutton", name="Число мест").fill("2")
    read.press("Enter")
    expect(upload).to_contain_text("Порядок доказан · 5 из 7")
    expect(ui.locator("#lvNames")).to_contain_text("North → West")
    if snapshots:
        ui.locator("#lvReview").screenshot(path=snapshots / f"csv-{width}.png")
    scores.set_input_files(directory / "source/examples/partial-flags.csv")
    read.click()
    expect(upload).to_contain_text("Нужен заголовок")
    fits()
    ui.locator("#lvReview summary").press("Space")
    print(width, "PASS live ranking, 12 cases, CSV, export, undo and steps", n, flush=True)


def inspect(browser, directory, width, snapshots, issued):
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
    keys_check(page, directory, width, snapshots)
    repair_check(page, directory, width, snapshots)
    live_check(page, directory, width, snapshots)
    order = page.locator("#order")
    expect(order.locator("#orUnion")).to_have_text("944")
    expect(order.locator("#orTieBreak")).to_contain_text("все 9 способов")
    expect(order.locator("#orSaving")).to_contain_text("108 строк (11,4%)")
    expect(order.locator("#orBest")).to_have_text("836")
    expect(order.locator("#orMap .sent")).to_have_count(34)
    expect(order.locator("#orMap .pending")).to_have_count(13)
    expect(order.locator("#orMap i")).to_have_count(228)
    toggles = [order.get_by_role("button", name=f"+ {size} ·") for size in [29, 27, 51]]
    mask = 0
    for bit in [0, 1, 0, 2, 0, 1, 0, 2]:
        toggles[bit].press("Space" if bit else "Enter")
        mask ^= 1 << bit
        floor = [816, 821, 825, 830, 818, 823, 831, 836][mask]
        extra = [0, 29, 27, 56, 51, 80, 78, 107][mask]
        expect(toggles[bit]).to_have_attribute("aria-pressed", str(bool(mask & (1 << bit))).lower())
        expect(order.locator("#orRange")).to_have_text(
            "836 строк" if mask == 7 else f"{floor}–836 строк"
        )
        expect(order.locator("#orCost")).to_contain_text(f"836 + {extra} = {836 + extra}")
        expect(order.locator("#orMap .added")).to_have_count(mask.bit_count())
        fits()
        if snapshots and mask in (0, 7):
            label = "order" if not mask else "augmented"
            order.screenshot(path=snapshots / f"{label}-{width}.png")
    order.locator("#orDetail summary").press("Enter")
    claim = order.get_by_role("combobox", name="Сравнение из доказательства")
    expect(claim.locator("option")).to_have_count(41)
    expect(order.locator("#orWhy")).to_contain_text("-38 → 1")
    for i in range(41):
        claim.select_option(str(i))
        expect(order.locator("#orGap")).to_contain_text("против")
    fits()
    order.locator("#orDetail summary").press("Space")
    order.locator("#orTrials summary").press("Enter")
    rule = order.get_by_role("combobox", name="Правило исключения и группировка")
    places = order.get_by_role("combobox", name="Сколько первых мест проверить")
    for variant, values in {
        "primary": [687, 836, 836, 999, 1155],
        "broad": [2081, 2637, 2699, 2877, 3016],
        "subject": [2285, 2386, 2386, 2585, 2685],
    }.items():
        rule.select_option(variant)
        for k, minimum in zip([1, 5, 10, 20, 42], values):
            places.select_option(str(k))
            expect(order.locator("#orMinimum")).to_have_text(str(minimum))
            fits()
    expect(order.locator("#orResult")).to_contain_text("не дал экономии")
    order.locator("#orTrials summary").press("Space")
    print(width, "PASS 8 disclosure states, 41 claims and 15 ordered shortlists")
    code = page.locator("#codes")
    expect(code.locator("#codeAcc")).to_have_text("1,112%")
    expect(code.locator("#codeRank")).to_have_text("102")
    expect(code.locator("#codeChart .active")).to_have_count(1)
    expect(code.locator("#codeMatch")).to_contain_text("5 050 000")
    expect(code.locator("#codeWinner")).to_have_text("Впереди соперник")
    if snapshots:
        code.screenshot(path=snapshots / f"codes-{width}.png")
    code.get_by_role("button", name="Прибавить 1").press("Enter")
    expect(code.locator("#codeAcc")).to_have_text("74,774%")
    expect(code.locator("#codeRank")).to_have_text("36")
    expect(code.locator("#codeMatch")).to_contain_text("5 100 000 из 5 100 000")
    copies = code.locator("#codeCopies")
    copies.locator("summary").press("Enter")
    expect(copies.locator("#codeRanks")).to_have_text("102 → 36 из 102")
    count = copies.get_by_role("combobox", name="Как учитывать совпадающие столбцы")
    for variant in ("collapsed_fixed", "collapsed_reduced"):
        count.select_option(variant)
        expect(copies.locator("#codeRanks")).to_have_text("92 → 27 из 92")
        expect(copies.locator("#codeFlips")).to_contain_text("65 из 91")
    twins = copies.get_by_role("combobox", name="Десять пар с одинаковыми прогнозами")
    for i in range(10):
        twins.select_option(str(i))
        expect(copies.locator("#codeNames")).not_to_be_empty()
    twins.select_option("3")
    expect(copies.locator("#codeNames")).to_contain_text("Inception V3 (tf2-preview)")
    fits()
    if snapshots:
        copies.screenshot(path=snapshots / f"copies-{width}.png")
    copies.locator("summary").press("Space")
    print(width, "PASS column multiplicity and two family corrections")
    trace = code.locator("#codeTrace")
    trace.locator("summary").press("Enter")
    source = trace.get_by_role("combobox", name="С чем сверить файл ImageNet из ModelPicker")
    expect(trace.locator("#codeFile")).to_contain_text("800 000 из 800 000")
    source.select_option("4070")
    expect(trace.locator("#codeFile")).to_contain_text("451 711")
    panel = trace.get_by_role("combobox", name="Где перемешать строки, модели и коды")
    for value, count in [
        ("pacs", "3 794"),
        ("imagenet_v2_top-images", "6 714"),
        ("imagenet_v2_threshold-0.7", "7 318"),
        ("imagenet_v2_matched-frequency", "7 960"),
    ]:
        panel.select_option(value)
        expect(trace.locator("#codeForced")).to_contain_text(count)
    trial = trace.get_by_role("combobox", name="Проверить соответствие строк")
    trial.select_option("twins")
    expect(trace.locator("#codeProof")).to_contain_text("двойников")
    trial.select_option("break")
    expect(trace.locator("#codeProof")).to_contain_text("Противоречие в столбце D")
    fits()
    if snapshots:
        trace.screenshot(path=snapshots / f"trace-{width}.png")
    trial.select_option("valid")
    expect(trace.locator("#codeProof")).to_contain_text("40 пар")
    trace.locator("summary").press("Space")
    print(width, "PASS lineage, four panels, mapping and tamper")
    expect(code.locator("#codeWinner")).to_have_text("Впереди ResNet 50")
    peer = code.get_by_role("combobox", name="Соперник для сравнения")
    peer.select_option("56")
    expect(code.locator("#codeWinner")).to_have_text("Различие незначимо")
    for factor in ("5151", "10302", "1"):
        code.get_by_role("combobox", name="Порог точного теста Мак-Немара").select_option(factor)
        assert page.evaluate(
            """factor=>{
          const tags=(type)=>Array.from(byId("codeLine").children).flatMap(
            (t,i)=>t.classList.contains(type)?[demo.reassessment.diagnostic.audit.candidates[0].comparisons[i].peer]:[]);
          const expected=demo.reassessment.correction[factor].original;
          return JSON.stringify(tags("reverse"))===JSON.stringify(expected.reversed) &&
            JSON.stringify(tags("change"))===JSON.stringify(expected.rejection_changed);
        }""",
            factor,
        )
    code.locator("#codeReview summary").press("Enter")
    group = code.get_by_role("combobox", name="Группа прогнозов для проверки очереди")
    rule = code.get_by_role("combobox", name="Какие ответы считать верными")
    panel_data = json.loads(
        (directory / "source/benchmarks/reassessment/results/summary.json").read_bytes()
    )
    for group_id, group_row in panel_data["panels"].items():
        group.select_option(group_id)
        for policy_id, row in group_row.items():
            rule.select_option(policy_id)
            table = code.locator("#codeRows tr").evaluate_all(
                "rows=>rows.map(r=>[Number(r.cells[1].textContent),Number(r.cells[2].textContent)])"
            )
            assert table == [
                [row["methods"][m]["hits"], row["methods"][m]["missed"]]
                for m in ("exclusion", "revision", "p", "log_p", "gap", "input")
            ]
            fits()
    group.select_option("literal")
    rule.select_option("full")
    expect(code.locator("#codeVerdict")).to_contain_text("81 из 86")
    if snapshots:
        code.screenshot(path=snapshots / f"codes-open-{width}.png")
    code.locator("#codeReview summary").press("Enter")
    peer.select_option("0")
    code.get_by_role("button", name="Как в файле").press("Space")
    expect(code.locator("#codeRank")).to_have_text("102")
    print(width, "PASS ImageNet ranks, peer, 303 thresholds, 48 holdout cells and keyboard")
    links = page.locator("#links")
    page.locator("#sections summary").press("Enter")
    page.get_by_role("link", name="Связи", exact=True).press("Enter")
    expect(links.locator("#lkTotals")).to_have_text("774 → 1 622")
    expect(links.locator("#lkJoint")).to_have_text("−15 315 … −1 617")
    expect(links.locator("#lkSeparate")).to_have_text("−21 931 … +1 618")
    expect(links.locator("#lkConclusion")).to_contain_text("Модель B впереди")
    links.locator("#lkNames summary").press("Enter")
    expect(links.locator("#lkFullB")).to_contain_text("width 192")
    links.locator("#lkNames summary").press("Space")
    links.get_by_role("button", name="Смена лидера", exact=True).press("Enter")
    expect(links.locator("#lkJoint")).to_have_text("−10 471 … +2 272")
    left = links.get_by_role("combobox", name="Модель A", exact=True)
    right = links.get_by_role("combobox", name="Модель B", exact=True)
    left.select_option("22")
    right.select_option("1")
    expect(links.locator("#lkJoint")).to_have_text("0")
    expect(links.locator("#lkConclusion")).to_contain_text("счёт равный")
    left.select_option("5")
    right.select_option("0")
    expect(links.locator("#lkJoint")).to_have_text("+1 617 … +15 315")
    links.get_by_role("button", name="Пример выигрыша").press("Space")
    assert page.evaluate("""() => {
      const rows=demo.linkage.endpoints;
      let n=0;
      rows.pairs.forEach(([i,j],k)=>{
        if(j>=102)return;
        const [a,b]=rows.bounds[k];
        if (a>0||b<0) n++;
        const gap=demo.linkage.summary.nominal_hits[i]-demo.linkage.summary.nominal_hits[j];
        if(gap<a || gap>b) throw Error('Bad nominal gap');
      });
      return n===1622;
    }""")
    control = links.get_by_role("combobox", name="Контрольная пара с известными файлами")
    order = links.get_by_role("combobox", name="В каком порядке открывать классы")
    budget = links.get_by_role("slider", name="Открыто классов")
    for index, case in enumerate(page.evaluate("demo.linkage.recovery.pairs")):
        control.select_option(str(index))
        for choice, key in [("synset", "synset"), ("width", "width_first")]:
            order.select_option(choice)
            links.get_by_role("button", name="Узнать лидера").press("Enter")
            expect(budget).to_have_value(str(case[key][1]))
            expect(links.locator("#lkStatus")).to_contain_text("впереди минимум")
            budget.press("ArrowLeft")
            expect(links.locator("#lkStatus")).not_to_contain_text("впереди минимум")
            links.get_by_role("button", name="Сузить до 1 п. п.").press("Enter")
            expect(budget).to_have_value(str(case[key][0]))
            budget.press("End")
            expect(links.locator("#lkLimit")).to_contain_text("0,00 п. п.")
            fits()
    control.select_option("0")
    expect(links.locator("#lkRemaining")).to_have_text("−74")
    links.get_by_role("button", name="Скрыть", exact=True).press("Space")
    expect(links.locator("#lkRemaining")).to_have_text("−4 979 … +5 254")
    links.get_by_role("button", name="Сузить до 1 п. п.").press("Enter")
    if snapshots:
        links.screenshot(path=snapshots / f"linkage-{width}.png")
    print(width, "PASS 5151 linked gaps, endpoints, 12 recovery curves and keyboard")
    mode = page.get_by_role("combobox", name="Что известно о девятом задании")
    panel_choice = page.get_by_role("combobox", name="CIFAR-10H · те же первые 158 пар")
    expect(page.locator("#pubMin")).to_have_text("7–8")
    assert page.locator("#pubMin").bounding_box()["height"] < 56
    mode.select_option("drop")
    expect(page.locator("#pubMin")).to_have_text("7")
    expect(page.locator("#pubStory")).to_contain_text("0,0625")
    mode.select_option("keep")
    expect(page.locator("#pubMin")).to_have_text("8")
    expect(page.locator("#pubStory")).to_contain_text("0,0703125")
    mode.select_option("hidden")
    public_data = json.loads(
        (directory / "source/benchmarks/public_proof/results/summary.json").read_bytes()
    )
    for key, row in public_data.items():
        panel_choice.select_option(key)
        value = page.locator("#pubRange").inner_text().replace("\xa0", "").replace("\u202f", "")
        assert str(row["lower"]) in value and str(row["alternative"]) in value
    panel_choice.select_option("5592-majority")
    panel_choice.press("Tab")
    expect(page.locator("#pubFiles summary")).to_be_focused()
    if snapshots:
        page.locator("#public").screenshot(path=snapshots / f"public-{width}.png")
    page.locator("#pubFiles summary").press("Enter")

    def upload_scores(path, proof, pin):
        page.get_by_label("Баллы · scores.csv").set_input_files(path)
        page.get_by_label("Основание · anchor.json").set_input_files(proof / "anchor.json")
        page.get_by_label("Метки · proof.json").set_input_files(proof / "proof.json")
        page.get_by_label("Доверенный SHA-256 файла anchor.json").fill(pin)
        page.get_by_role("button", name="Проверить метки").press("Enter")

    result = page.locator("#pubResult")
    sample = directory / "public-example"
    pin = (sample / "anchor.sha256").read_text().strip()
    csv = directory / "source/examples/public-scores.csv"
    upload_scores(csv, sample, "0" * 64)
    expect(result).to_contain_text("Контрольная сумма не совпала")
    upload_scores(csv, sample, pin)
    expect(result).to_contain_text("Нижняя граница 7.")
    changed = json.loads((sample / "proof.json").read_bytes())
    changed["rows"][0][1] ^= 1
    page.locator("#pubProof").set_input_files(
        {
            "name": "proof.json",
            "mimeType": "application/json",
            "buffer": (json.dumps(changed, sort_keys=True, separators=(",", ":")) + "\n").encode(),
        }
    )
    button("Проверить метки")
    expect(result).to_contain_text("Строки не соответствуют")
    joint = directory / "joint-example"
    pin = (joint / "anchor.sha256").read_text().strip()
    upload_scores(joint / "scores.csv", joint / "bundle", pin)
    expect(result).to_contain_text("Нижняя граница 6.")
    page.locator("#pubPrices").set_input_files(joint / "prices.json")
    button("Проверить метки")
    expect(result).to_contain_text("Открыто меток 10. Доказан точный минимум.")
    upload_scores(csv, sample, (sample / "anchor.sha256").read_text().strip())
    expect(result).to_contain_text("Веса от другого доказательства.")
    page.locator("#pubPrices").set_input_files([])
    upload_scores(joint / "scores.csv", joint / "bundle", pin)
    expect(result).to_contain_text("Нижняя граница 6.")
    if issued:
        for key, row in public_data.items():
            case = issued / key
            page.locator("#pubPrices").set_input_files(case / "prices.json")
            upload_scores(
                case / "scores.csv", case / "bundle", (case / "bundle.sha256").read_text().strip()
            )
            expect(result).to_contain_text("Подтверждено сравнений 158", timeout=30000)
            value = result.inner_text().replace("\xa0", "").replace("\u202f", "")
            for k in ("revealed", "lower", "rejections"):
                assert str(row[k]) in value
            assert f"значимых {row['rejections']}." in value
            fits()
        print(width, "PASS public disclosure bounds and test decisions in four 80-system panels")
    if snapshots:
        page.locator("#pubFiles").screenshot(path=snapshots / f"files-{width}.png")
    button("Очистить поля")
    expect(page.locator("#pubPin")).to_have_value("")
    page.locator("#pubFiles summary").press("Enter")
    page.evaluate("window.scrollTo(0,0)")
    if snapshots:
        page.screenshot(path=snapshots / f"reader-{width}.png")
        page.locator("#vision").screenshot(path=snapshots / f"vision-{width}.png")
        page.locator("#sampling").screenshot(path=snapshots / f"risk-{width}.png")
        page.locator("#external").screenshot(path=snapshots / f"external-{width}.png")
    chooser = page.get_by_role("slider", name="Первые пары в очереди")
    models = page.get_by_role("combobox", name="Группа моделей DS3Lab")
    exclusion = page.get_by_role("combobox", name="Исключить изображение")
    expect(page.locator("#visionFound")).to_have_text("21 из 21")
    expect(page.locator("#visionDots .flip")).to_have_count(21)
    expect(page.locator("#visionDots .missed")).to_have_count(0)
    button("Первые 32")
    expect(page.locator("#visionFound")).to_have_text("16 из 21")
    expect(page.locator("#visionDots .missed")).to_have_count(5)
    chooser.press("Home")
    expect(chooser).to_have_value("1")
    chooser.press("End")
    expect(chooser).to_have_value("400")
    button("5% всех пар")
    page.locator("#visionExamples summary").click()
    example = page.get_by_role("combobox", name="Место в очереди")
    for panel, rule, found, total in (
        ("5592", "majority", "21 из 21", 8983),
        ("5592", "agreement", "41 из 44", 9026),
        ("4070", "majority", "25 из 25", 9544),
        ("4070", "agreement", "59 из 78", 9505),
    ):
        models.select_option(panel)
        exclusion.select_option(rule)
        expect(page.locator("#visionFound")).to_have_text(found)
        assert int("".join(page.locator("#visionMinLabel").inner_text().split())) == total
        example.press("End")
        expect(example).to_have_value("399")
        button("Следующая смена вывода")
        expect(example).not_to_have_value("399")
        fits()
        assert page.evaluate("""() => {
            const pick=byId("visionExample");
            const key=byId("visionPanel").value+"-"+byId("visionRule").value;
            return demo.vision.rankings[key].every((r,k)=>{
                pick.selectedIndex=k;
                pick.dispatchEvent(new Event("change"));
                const vals=Array.from(byId("visionCosts").rows,v=>Number(v.cells[1].textContent.replace(/\\s/g,"")));
                return JSON.stringify(vals)===JSON.stringify([r[10],r[11],r[12],r[13],r[9]]);
            });
        }""")
    page.get_by_text("Почему в статье и файлах разные числа оценок?").click()
    expect(page.locator("#visionStress")).to_contain_text("решения — 91.")
    expect(page.locator("#visionControls")).to_contain_text("59 из 78")
    fits()
    if snapshots:
        page.locator("#vision").screenshot(path=snapshots / f"vision-open-{width}.png")
    trial = page.get_by_role("slider", name="Номер выборки")
    method = page.get_by_role("combobox", name="Как ограничить число пропусков")
    mode = page.get_by_role("combobox", name="Что должно сохраниться")
    design = page.get_by_role("combobox", name="Откуда брать выборку")
    policy = page.get_by_role("combobox", name="Какие задания исключать")
    size = page.get_by_role("combobox", name="Бюджет проверки")
    expect(page.locator("#riskCount")).to_have_text("601 из 861")
    expect(page.locator("#riskLimit")).to_have_text("116")
    expect(page.locator("#riskGlobal")).to_have_text("580,4")
    button("Сверить с полной проверкой")
    expect(page.locator("#riskTruth")).to_contain_text("Осталось 66")
    expect(page.locator("#riskTruth")).to_contain_text("для 3 пар")
    method.select_option("joint")
    expect(page.locator("#riskTruth")).to_be_hidden()
    expect(page.locator("#riskCount")).to_have_text("594 из 861")
    mode.select_option("individual")
    expect(page.locator("#riskCount")).to_have_text("640 из 861")
    mode.select_option("sign")
    expect(page.locator("#riskCount")).to_have_text("705 из 861")
    trial.press("End")
    expect(page.locator("#riskIndex")).to_have_text("128 из 128")
    for choice in ("all", "hybrid", "uniform"):
        design.select_option(choice)
        for pct in ("10", "20", "5"):
            size.select_option(pct)
            fits()
    policy.select_option("all_issues")
    design.select_option("invalid")
    expect(trial).to_be_disabled()
    expect(page.locator("#riskStatus")).to_contain_text("без гарантии")
    button("Сверить с полной проверкой")
    expect(page.locator("#riskTruth")).to_contain_text("занижена на 57")
    fits()
    if snapshots:
        page.locator("#sampling").screenshot(path=snapshots / f"control-{width}.png")
    design.select_option("uniform")
    expect(trial).to_be_enabled()
    page.get_by_text("Откуда берётся граница и что означает риск 5%").click()
    pair = page.get_by_role("combobox", name="Какую пару проверить дальше")
    expect(page.locator("#focusTarget")).to_have_text("464")
    pair.press("End")
    button("Показать смену вывода")
    expect(page.locator("#focusDecision")).to_contain_text("После проверки различие значимо")
    button("Показать смену вывода")
    expect(page.locator("#focusDecision")).to_contain_text("После проверки различие незначимо")
    expect(page.locator("#focusTarget")).to_have_text("844")
    if snapshots:
        page.locator("#focused").screenshot(path=snapshots / f"focus-{width}.png")
    button("Показать смену вывода")
    expect(page.locator("#focusNames")).to_contain_text("mistralai")
    assert page.evaluate("""() => {
        const el=byId("focusPair");
        return demo.risk.followup.cases.every((r,i)=>{
          el.selectedIndex=i;
          el.dispatchEvent(new Event("change"));
          return ["Target","Index","All"].every((key,j)=>
            Number(byId("focus"+key).textContent.replace(/\\s/g,""))===[r.targeted,r.index,r.all][j]);
        });
    }""")
    fits()
    budget = page.get_by_role("slider", name="Доля заданий для проверки")
    strategy = page.get_by_role("combobox", name="Как выбрать задания")
    metric = page.get_by_role("combobox", name="Сравнить способы отбора")
    cap = page.get_by_role("slider", name="Ещё исключить не более")
    expect(page.locator("#auditFound")).to_have_text("18 из 106")
    expect(page.locator("#auditStable")).to_have_text("840 из 861")
    expect(page.locator("#auditBase")).to_contain_text("выше на 138")
    budget.press("Home")
    expect(page.locator("#auditReviewed")).to_have_text("0 из 5 653")
    budget.press("End")
    expect(cap).to_be_disabled()
    expect(page.locator("#auditStable")).to_have_text("861 из 861")
    expect(page.locator("#auditFound")).to_have_text("106 из 106")
    budget.press("Home")
    for _ in range(3):
        budget.press("ArrowRight")
    button("Взять остаток по разметке")
    expect(page.locator("#auditStable")).to_have_text("689 из 861")
    metric.select_option("captured_events")
    expect(page.locator("#auditBars .selected")).to_contain_text("3 952")
    for choice in ("discordance", "influence", "consensus"):
        strategy.select_option(choice)
        fits()
    metric.select_option("hits")
    expect(page.locator("#auditFound")).to_have_text("60 из 106")
    button("Взять остаток по разметке")
    expect(page.locator("#auditStable")).to_have_text("755 из 861")
    cap.press("Home")
    expect(page.locator("#auditStable")).to_have_text("861 из 861")
    page.get_by_text("Почему можно найти больше ошибок и получить худшую оценку").click()
    page.get_by_text("Что меняется при замене ключа вместо исключения вопроса").click()
    fits()
    assert page.evaluate("""() => Object.values(demo.external.protected).every(
        rows=>rows.length===8 && rows.every(v=>v.length===107 && v[0]===861 &&
        v.every((x,i)=>x>=0 && (i===0 || x<=v[i-1]))))""")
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
    method = page.get_by_role("combobox", name="Как проверять значимость")
    target = page.get_by_role("combobox", name="Какие сравнения проверить")
    prompt = page.locator("#reviewPrompt")
    expect(prompt).to_contain_text("id7978")
    expect(page.locator("#settled")).to_have_text("1 308 из 1 326")
    yes = page.get_by_role("button", name="Засчитать · 1", exact=True)
    yes.press("Enter")
    expect(page.locator("#reviewPath")).to_contain_text("id7978 → 1")
    button("Назад на шаг")
    expect(prompt).to_contain_text("id7978")
    button("Не засчитать · 0")
    button("Сначала")
    common = page.get_by_role("checkbox", name="Одно решение для всех десяти групп")
    common.check()
    expect(page.locator("#settled")).to_have_text("1 316 из 1 326")
    button("Не засчитать · 0")
    expect(page.locator("#reviewList li")).to_have_count(5)
    button("Назад на шаг")
    yes.click()
    expect(page.locator("#reviewList li")).to_have_count(11)
    common.uncheck()
    fits()
    if snapshots:
        page.locator("#review").screenshot(path=snapshots / f"review-{width}.png")
    target.select_option("1")
    expect(prompt).to_have_text("Проверка завершена")
    expect(page.locator("#reviewStatus")).to_contain_text("разница значима")
    expect(page.locator("#giveZero")).to_be_hidden()
    target.select_option("8")
    expect(prompt).to_contain_text("id7978")
    yes.press("Space")
    expect(prompt).to_have_text("Проверка завершена")
    expect(page.locator("#reviewUndo")).to_be_focused()
    method.select_option("holm")
    expect(prompt).to_contain_text("id8113")
    expect(page.locator("#settled")).to_have_text("1 310 из 1 326")
    common.check()
    expect(page.locator("#settled")).to_have_text("1 318 из 1 326")
    button("Не засчитать · 0")
    expect(page.locator("#reviewList li")).to_have_count(3)
    common.uncheck()
    target.select_option("17")
    expect(target.locator("option:checked")).to_have_text("18. Mistral-Large / Mistral Small 3.1")
    page.get_by_text("Сколько уточнений потребуется").click()
    expect(page.locator("#reviewCost")).to_contain_text("3,85")
    for _ in range(10):
        if not yes.is_visible():
            break
        yes.click()
    expect(prompt).to_have_text("Проверка завершена")
    fits()
    if snapshots:
        page.locator("#review").screenshot(path=snapshots / f"completed-{width}.png")
    button("Сначала")
    if width == 1400:
        paths = page.evaluate("""() => {
          let paths = 0;
          for (const mode of ["individual", "holm"]) {
            const table = policies[mode];
            for (let j=-1; j<table.pairs.length; j++) {
              const filter = j<0 ? (1<<table.pairs.length)-1 : 1<<j;
              const tree = reviewTree(table.changes,filter);
              const ref = j<0 ? table.review.adaptive.sum : table.review.single[j].adaptive;
              let tally = 0;
              for (const [i,code] of table.changes.entries()) {
                let node = tree, asked = 0;
                while (node.bit) {
                  if (node.bit & asked) throw Error("Repeated query");
                  asked |= node.bit;
                  node = i & node.bit ? node.one : node.zero;
                  tally++;
                }
                if (node.unresolved || node.always !== (code & filter)) throw Error("Wrong leaf");
                paths++;
              }
              if (tree.total !== ref || tally !== ref) throw Error("Wrong cost");
            }
          }
          return paths;
        }""")
        assert paths == 42 * 1024
        print(paths, "offline paths reproduce decision vectors and Python totals")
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
        "PASS offline, vision, 1600 examples, sampling, invalid control, keyboard, p bounds, modified proof, wrong pin, valid files, missing rows, viewport, console",
    )
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--snapshots", type=Path)
    parser.add_argument("--issued", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (390, 1400):
            inspect(browser, args.directory.resolve(), width, args.snapshots, args.issued)
        browser.close()
