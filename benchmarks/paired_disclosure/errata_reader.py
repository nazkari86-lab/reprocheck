"""A standalone and embedded page with the same pinned public review problem."""

import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "errata"


def errata(output):
    data = {}
    for name in ["panel", "alignment", "controls", "report", "history"]:
        raw = (HERE / (name + ".json")).read_bytes()
        data[name] = json.loads(raw)
    if sha256((HERE / "panel.json").read_bytes()).hexdigest() != data["report"]["panel_sha256"]:
        raise ValueError("errata panel digest")
    data["audit"] = data.pop("alignment")["audit"]
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    js = (
        f'<script type="application/octet-stream" id="erData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    target = output / "errata"
    target.mkdir(exist_ok=True)
    (target / "ERRATA.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Проверка спорных ответов")
        + css
        + "</style><main><noscript>Для пересчёта нужен JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.55.0 · Аудит спорных вопросов · Работа без сети</footer></main></html>"
    )
    return dict(er_html=html, er_css=css, er_js=js)
