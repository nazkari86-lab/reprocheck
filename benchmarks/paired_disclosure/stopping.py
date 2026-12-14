"""Build the standalone and embedded stopping-policy reviewers."""

from base64 import b64encode
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "adaptive_prefix"


def stopping(output):
    raw = (HERE / "patterns.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != "c3b3e50f9dbdc5047e2155491f8ae40e6087b8176a46e311cb5a04e51d30e05e"
    ):
        raise ValueError("anonymous row frequencies changed")
    full = json.loads((HERE / "observed.json").read_bytes())
    table = full["summary"]["support"]
    pool = json.loads((HERE / "pool-results.json").read_bytes())
    table["pool"] = pool["results"]["support"]["summary"]
    transfer = (HERE / "transfer-counts.json").read_bytes()
    if (
        sha256(transfer).hexdigest()
        != "7d54d2f87aa027300820d5c933830ce2ccf001fa834aab93af20a77363dd3f08"
    ):
        raise ValueError("transfer frequencies changed")
    repeated = json.loads((HERE / "transfer-results.json").read_bytes())["summary"]
    toy = [[0, 0] for _ in range(8)]
    rows = json.loads((HERE.parents[1] / "examples/stop.json").read_bytes())["rows"]
    bits = json.loads((HERE.parents[1] / "examples/stop-key.json").read_bytes())["labels"]
    for r, b in zip(rows, bits, strict=True):
        toy[int(r, 2)][int(b)] += 1
    data = dict(
        transfer={name: x[0] for name, x in json.loads(transfer).items()},
        again={p: [100 * float(Fraction(v["coverage"])), v["forced"]] for p, v in repeated.items()},
        hist=json.loads(raw),
        toy=toy,
        models=json.loads((HERE / "protocol.json").read_bytes())["models"],
        affected=[n for n, _, _ in full["local_failures"]["support"]],
        summary={
            p: [100 * float(Fraction(v["coverage"])), v["forced_rows"]] for p, v in table.items()
        },
    )
    payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    js = (
        f'<script type="application/octet-stream" id="spData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    target = output / "stopping"
    target.mkdir(exist_ok=True)
    (target / "STOP.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Длина рейтинга")
        + css
        + "</style><main><noscript>Для расчёта включите JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.48.0 · Открытые данные UCR · Архив HIVE-COTE 2.0 · Расчёт без сети</footer></main></html>"
    )
    return dict(stopping_css=css, stopping_html=html, stopping_js=js)
