"""Assemble the linked-order demonstration with no private holder files."""

from base64 import b64encode
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "double_release"


def double_fragment(output):
    public = output / "two-orders"
    entries = {}
    summary = json.loads((HERE / "results.json").read_bytes())["splits"]
    for name in ("toy", "SNLI_test", "MNLI_test", "SNLI_dev", "MNLI_dev"):
        d = public / name
        meta = summary.get(name, {})
        files = {
            p.name: p.read_text()
            for p in sorted(d.iterdir())
            if p.suffix in {".anchor", ".proof", ".json", ".pin"}
        }
        counts = {
            k: [item[tag]["keys"] for tag in ("A", "B", "AB")]
            for k, item in meta.get("cuts", {}).items()
        }
        entries[name] = dict(
            files=files,
            all=meta.get("all"),
            joined=meta.get("joined"),
            counts=counts or {"1": ["2", "3", "1"]},
        )
    payload = b64encode(json.dumps(entries, separators=(",", ":")).encode()).decode()
    module = b64encode((output / "sealed-example/reprocheck_rank.wasm").read_bytes()).decode()
    js = (
        f'<script type="application/octet-stream" id="drPayload">{payload}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    html = (HERE / "reader.html").read_text()
    css = (HERE / "reader.css").read_text()
    (public / "CHECK.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Что выдаёт второй рейтинг?")
        + css
        + "</style><main><noscript>Для проверки включите JavaScript.</noscript>"
        + html
        + f'<script type="application/wasm" id="srModule">{module}</script>'
        + js
        + '<footer>ReproCheck 0.47.0 · <a href="THIRD-PARTY.txt">Лицензии библиотек</a></footer></main></html>'
    )
    return dict(double_css=css, double_html=html, double_js=js)
