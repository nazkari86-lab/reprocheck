"""Pack the same review sessions for the complete reader and compact replay."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from sealed import HEAD

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "adaptive_review"


def review_tree(output):
    panel = json.loads((ROOT / "errata/panel.json").read_bytes())
    edits = json.loads((ROOT / "errata/controls.json").read_bytes())["latest"]["edits"]
    data = {
        k: json.loads((HERE / (k + ".json")).read_bytes())
        for k in ("plans", "bounds", "forecast", "observed")
    }
    data.update(panel=panel, edits=edits, flags=data.pop("observed")["flags"])
    for name, group in data["plans"].items():
        obj = panel if name == "primary" else dict(panel, edits=edits)
        digest = sha256(
            (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()
        ).hexdigest()
        if any(p["panel_sha256"] != digest for p in group.values()):
            raise ValueError("review plan mismatch")
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    js = (
        f'<script type="application/octet-stream" id="arData">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    target = output / "review"
    target.mkdir(exist_ok=True)
    (target / "REVIEW.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Очередь проверки")
        + css
        + "</style><main><noscript>Для пересчёта нужен JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.57.0 · MMLU-ProX, ChaosNLI и прогнозы Baan и соавторов · Работа без сети</footer></main></html>"
    )
    return dict(ar_css=css, ar_html=html, ar_js=js)
