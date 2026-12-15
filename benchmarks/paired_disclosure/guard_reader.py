"""Compute every selectable replay with the installed audit code at build time."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from sealed import HEAD

from reprocheck.ballot_review import dialog
from reprocheck.one_error import progress
from reprocheck.public_review import encode, require

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "one_error"


def read(folder, name):
    return json.loads((folder / (name + ".json")).read_bytes())


def history_trace(plan, fail):
    rows = []
    stages = []
    while True:
        state = progress(plan, rows)
        step = state["phase"]
        if step == "done":
            break
        idx = state["id"]
        stages.append(step)
        rows.append([idx, idx == "6192" if fail == -2 else len(rows) == fail])
    init = {k: b for (k, b), s in zip(rows, stages, strict=True) if s == "ask"}
    event = plan["events"][0]

    def diff(d):
        return event["gap"] + sum(event["shifts"].get(k, 0) * b for k, b in d.items())

    out = diff(state["values"])
    require((out < 0) == (fail != -2), "historical transcript")
    return dict(rows=rows, stages=stages, first=diff(init), last=out, conflict=state["conflict"])


def vote_trace(plan, slots, fail):
    first = []
    rows = []
    steps = []
    it = dialog(plan, 100)
    try:
        k, slot, phase = next(it)
        while True:
            require(k == "0", "unexpected example item")
            y = (slot in slots) ^ (len(rows) == fail)
            if phase == "read":
                first.append(y)
            rows.append([k, slot, y])
            steps.append(phase)
            k, slot, phase = it.send(y)
    except StopIteration as done:
        state = done.value
    require(state["values"] == {"0": False}, "vote example")
    return dict(rows=rows, stages=steps, first=sum(first) >= 51, conflict=state["conflict"])


def examples():
    policy = read(HERE, "policies")
    hist = policy["panels"]["history"]
    panel = read(ROOT / "errata", "panel")
    panel["edits"] = read(ROOT / "errata", "controls")["latest"]["edits"]
    require(sha256(encode(panel)).hexdigest() == hist["panel_sha256"], "history panel")
    tag = "SNLI_dev"
    j = 66
    codes = read(ROOT / "adaptive_review", "batches")[tag][j]
    ballots = read(HERE, "counts")[tag][j]
    plan = policy["groups"][tag][j]
    example = dict(
        models=["m" + str(i) for i in range(5)],
        languages=["original"],
        subjects=dict(block=[[str(i), "A", [code], "AB"] for i, code in enumerate(codes)]),
        edits=[[str(i), "~"] for i in range(len(codes))],
    )
    require(
        sha256(encode(example)).hexdigest() == plan["panel_sha256"] and ballots[0] == 51,
        "vote panel",
    )
    slots = sorted(
        range(1, 101), key=lambda slot: sha256(f"rc57/{tag}/{j}/0/{slot}".encode()).digest()
    )[:51]
    jobs = {str(i): history_trace(hist, i) for i in range(-2, 4)}
    votes = [vote_trace(plan, slots, i) for i in range(-1, 100)]
    require(len(votes[0]["rows"]) == 151, "knife edge")
    return dict(
        hist=jobs,
        votes=votes,
        slots=sorted(slots),
        counts=ballots,
        panels=[panel, example],
        hashes=[hist["panel_sha256"], plan["panel_sha256"]],
        risk=read(HERE, "votes")["summary"],
    )


def guard(output):
    payload = b64encode(encode(examples())).decode()
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    js = (
        f'<script type="application/octet-stream" id="grData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    target = output / "guard"
    target.mkdir(exist_ok=True)
    (target / "GUARD.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Одна ошибка в рейтинге")
        + css
        + "</style><main><noscript>Для пересчёта нужен JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.58.0 · MMLU-ProX, ChaosNLI и ответы моделей Baan и соавторов · Работа без сети</footer></main></html>"
    )
    return dict(gr_css=css, gr_html=html, gr_js=js)
