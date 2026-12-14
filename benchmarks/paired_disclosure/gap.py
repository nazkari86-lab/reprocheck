"""Build the conditional odds explorer with locally verified public evidence."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "conditional_gap"


def gap(output):
    def load(name, digest):
        raw = (HERE / (name + ".json")).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("unexpected drift " + name)
        return json.loads(raw)

    forecast = load("forecast", "be95bb909c225ae87408e7f9dda681cc42b2083cefeea0b992b7a77512f55120")
    observed = load("observed", "6744539574e72820649c443f4e31a757c6dd8fa3652dff553427e929d8966df4")
    scores = load("results", "a980f75f7d3143190470063e80d920e83194943dc826befe0564c749cfca84af")
    plan = load("protocol", "9f19f26b660db4663676914c3d92402e1c5422f435729cf5309f482f8ab7c132")
    data = dict(
        panels={n: [*v, observed["gaps"][n]] for n, v in forecast["panels"].items()},
        rules=forecast["rules"],
        tasks={n: v[0] for n, v in plan["tasks"].items()},
        totals={s: v["total"] for s, v in scores.items()},
    )
    payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    proof = HERE.parent / "pinned_gap"
    roster = (proof / "roster.txt").read_bytes()
    root = sha256(roster).hexdigest()
    packets = (proof / "packets.json").read_bytes()
    if (
        root != "df710b8eefae91dc95538e0cd5aa2fe151d412db66d8aada522a3bb086ad001c"
        or sha256(packets).hexdigest()
        != "38ca9b0ff110d49f029357c83b0c74ee53030e38046b49f80c582d2e6a99f14d"
    ):
        raise ValueError("pinned gap archive drift")
    wasm = b64encode((output / "sealed-example/reprocheck_rank.wasm").read_bytes()).decode()
    css = (HERE / "reader.css").read_text() + (proof / "reader.css").read_text()
    html = (
        (HERE / "reader.html")
        .read_text()
        .replace("<!-- pinned-gap -->", (proof / "reader.html").read_text())
    )
    js = (
        f'<script type="application/octet-stream" id="gpPackets" data-root="{root}">{b64encode(packets).decode()}</script>'
        f'<script type="application/octet-stream" id="gpData">{payload}</script><script>'
        + (HERE / "reader.js")
        .read_text()
        .replace("// pinned-gap", (proof / "reader.js").read_text())
        + "</script>"
    )
    target = output / "gap"
    target.mkdir(exist_ok=True)
    (target / "GAP.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Как проверить судью")
        + css
        + "</style><main><noscript>Включите JavaScript для проверки.</noscript>"
        + html
        + f'<script type="application/wasm" id="srModule">{wasm}</script>'
        + js
        + '<footer>ReproCheck 0.52.0 · OpenML-CC18 · <a href="THIRD-PARTY.txt">Лицензии библиотек</a></footer></main></html>'
    )
    return dict(gap_css=css, gap_html=html, gap_js=js)
