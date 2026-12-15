"""Embed the pinned multiclass replay in both readers."""

from base64 import b64encode
import hashlib
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "winner"
PINS = {
    "alignment": "52320aca4148e4e2b15e98d6e4ed195c6ab3afae426cba44703110c33eda696c",
    "results": "c1f7c76c65e25fdf1b1ee60d60c3a042ceb8f8c1d162fd25e1fb01b490db257b",
    "protocol": "ec54e64505fec74565428141c428ba42d0302b67d93330f3e6799d1ce7d46a3e",
    "forecast": "8d7f4d3e0c48d464b8f493b437a09180ca50e9cff0850125d21e9b65dd7cd26d",
    "observed": "b0d6523d059b3b1157f1ee4e2b97360a641662e03f106ed8059f89be6ac9527f",
    "precision": "73a5e729b83323e75016e95c30c74e98d396bf2f9bb27dae62359d60bbab114b",
}


def winner(output):
    def load(k):
        raw = (HERE / (k + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != PINS[k]:
            raise ValueError("Multiclass study changed " + k)
        return json.loads(raw)

    plan = load("protocol")
    public = load("forecast")["tasks"]
    observed = load("observed")["tasks"]
    data = {}
    for name, results in load("results").items():
        rows = public[name]["rows"]
        order = sorted(
            range(len(rows)), key=lambda i: hashlib.sha256(f"rc53/{name}/{i}".encode()).digest()
        )
        data[name] = dict(rows=rows, order=order, hits=observed[name], results=results)
    obj = dict(panels=plan["panels"], models=[x.split("_")[0] for x in plan["models"]], data=data)
    encoded = b64encode(json.dumps(obj, separators=(",", ":")).encode()).decode("ascii")
    js = (
        f'<script type="application/octet-stream" id="wnData">{encoded}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    target = output / "winner"
    target.mkdir(exist_ok=True)
    (target / "WINNER.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Проверка победителя")
        + css
        + "</style><main><noscript>Для расчётов нужен JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.57.0 · TabRepo · Все расчёты выполняются локально</footer></main></html>"
    )
    return dict(winner_css=css, winner_html=html, winner_js=js)
