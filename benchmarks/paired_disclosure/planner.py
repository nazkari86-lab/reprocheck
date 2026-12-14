"""Embed digest-checked public channel summaries and separate retrospective scores."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "release_planning"


def planning(output):
    d = output / "planner"
    source = json.loads((HERE / "tables.json").read_bytes())
    forecasts = json.loads((HERE / "predictions.json").read_bytes())
    actual = json.loads((HERE / "observed.json").read_bytes())["splits"]
    sensitivity = json.loads((HERE / "sensitivity.json").read_bytes())
    items = {}
    for name, table in source.items():
        raw = (d / (name + ".channel")).read_bytes()
        pin = forecasts[name]["channel_sha256"]
        if sha256(raw).hexdigest() != pin:
            raise ValueError("public channel digest mismatch")
        items[name] = dict(
            table=table,
            pin=pin,
            bin=b64encode(raw).decode(),
            expected=forecasts[name]["forecast"]["options"],
            measured=actual[name]["results"]["votes"]["full"],
            check=sensitivity[name],
        )
    payload = b64encode(json.dumps(items, separators=(",", ":")).encode()).decode()
    html = (HERE / "reader.html").read_text()
    css = (HERE / "reader.css").read_text()
    js = (
        f'<script type="application/octet-stream" id="plData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    (d / "PLAN.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "План публикации")
        + css
        + "</style><main><noscript>Для расчётов включите JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.49.0 · автономный расчёт</footer></main></html>"
    )
    return dict(planning_css=css, planning_html=html, planning_js=js)
