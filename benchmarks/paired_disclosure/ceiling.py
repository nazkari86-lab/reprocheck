"""Offline replay of the derived score-equality question sets."""

from base64 import b64encode
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "hit_ceiling"


def ceiling(output):
    def load(file, digest):
        raw = (HERE / file).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("changed inputs: " + file)
        return json.loads(raw)

    panels = load("counts.json", "7c433382c236c48da06cf307b3c029f76438d318d98cf6cb44129bb2949098e8")
    questions = load(
        "questions.json", "319a90e2a51e0a9498c02fc6cacab438a66520265dcac7e506105cebcaa140de"
    )
    methods = load(
        "results.json", "8faa05e88f9cd075076b5fc37433f4e28fddfe14aa1e58a8a844d0ed1482ac6b"
    )["methods"]
    models = json.loads((HERE / "protocol.json").read_bytes())["models"]
    labels = {
        "pool": "Без лимита, с неоднозначностью",
        "fixed1": "Фиксированная длина · 1",
        "cap1": "По голосам · 1",
        "both1": "Оба читателя · 1",
    }
    data = dict(
        panels={n: [v[0], questions[n]] for n, v in panels.items()},
        models=models,
        chart=[
            [s, 100 * float(Fraction(methods[m]["total"]["coverage"]))] for m, s in labels.items()
        ],
    )
    payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    js = (
        f'<script type="application/octet-stream" id="hcData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    target = output / "ceiling"
    target.mkdir(exist_ok=True)
    (target / "CEILING.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Предел угадывания")
        + css
        + "</style><main><noscript>Включите JavaScript для проверки.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.57.0 · UCR и HIVE-COTE 2.0 · Пересчёт без сети</footer></main></html>"
    )
    return dict(ceiling_css=css, ceiling_html=html, ceiling_js=js)
