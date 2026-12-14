"""Assemble the full reader and a separate public-only single-panel file."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "sealed_rank" / "demo"
HEAD = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; object-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>ReproCheck · Проверка рейтинга без ключа</title><style>
*{box-sizing:border-box}body{background:#f7f3e9;color:#142720;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;margin:0}
main{max-width:1060px;margin:auto;padding:6px clamp(17px,4vw,48px) 50px}
footer{font-size:14px;margin-top:14px}a{color:#155e4b}
"""
FOOT = """<footer>ReproCheck 0.47.0 · Проверка без сети · <a href="THIRD-PARTY.txt">Лицензии библиотек</a></footer>
</main></html>"""


def fragment(output):
    folder = output / "sealed-example"
    pins = json.loads((folder / "pins.json").read_bytes())
    entries = {}
    for name, pin in pins.items():
        p = folder / name
        panel, anchor, report, full, center = [
            (p / f"{s}.json").read_bytes()
            for s in ["panel", "anchor", "pruned-5", "direct-5", "center"]
        ]
        if sha256(anchor).hexdigest() != pin or json.loads(report)["pin"] != pin:
            raise ValueError("changed example")
        entries[name] = dict(
            panel=panel.decode(),
            anchor=anchor.decode(),
            pin=pin,
            report=report.decode(),
            directBytes=len(json.loads(full)["proof"]) // 2,
            center=json.loads(center)["center"],
        )
    module = b64encode((folder / "reprocheck_rank.wasm").read_bytes()).decode()

    def render(data):
        payload = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
        return (
            f'<script type="application/octet-stream" id="srPayload">{payload}</script>'
            f'<script type="application/wasm" id="srModule">{module}</script>'
            + "<script>"
            + (ROOT / "reader.js").read_text()
            + "</script>"
        )

    css = (ROOT / "reader.css").read_text()
    section = (ROOT / "reader.html").read_text()
    one = section.replace('<label id="srPick">', '<label id="srPick" hidden style="display:none">')
    single = (
        HEAD
        + css
        + "</style><main><noscript>Для проверки включите JavaScript.</noscript><p>CIFAR-10H · 4070</p>"
        + one
        + render({"human-4070": entries["human-4070"]})
        + FOOT
    )
    (folder / "VERIFY.html").write_text(single)
    return dict(sealed_css=css, sealed_html=section, sealed_js=render(entries))
