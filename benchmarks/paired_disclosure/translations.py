"""Package the public multilingual experiment and its independent reader."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "translations"
PINS = {
    "alignment": "6235ede037c3bb2a6b9679a1de28aaa945c45ce9eed63e30158fddf0d4cf1c1f",
    "files": "49d408e39258b176b30d726f9037ee2bbb174b045ecfa1ae640d8bb6b9c76edd",
    "format_protocol": "eebd6ce0e68da192f47fe5de9e552db5d20637cd328c507bcf319462ebcbb0ee",
    "formats": "d6447d8eb0fc1abf14203c19b83e4e0ba725b626dde83017699f73cb04db8aa1",
    "panels": "d16d9423c6182db147c1e92061104ee4495d053d68628ac3f8b9cd4dcd9a77df",
    "protocol": "c2a1f379f6436d14b3cab5a3e26194a2395e4b385c505579cca21ccb68911530",
    "results": "71100b79621f7f53ff9c928131a8e230a31f5bc4cb1d3dffb98da70502738d25",
    "transfer_alignment": "39ac614fbafb346b5739f8cd0aa2b6ba26dddd7ab93b03f77b2d5793da28c4e0",
    "transfer_files": "bcedd93483894748fb7e0b8b01a98facfbf6cd2f526e31c09ff5bb6a449dcac9",
    "transfer_panels": "fd8c1190448ab8d17d2ae24d38a605e72986b2f7b09845a0e1cb733964e8b027",
}


def translations(output):
    def load(k):
        raw = (HERE / (k + ".json")).read_bytes()
        if sha256(raw).hexdigest() != PINS[k]:
            raise ValueError("translation evidence drift " + k)
        return json.loads(raw)

    inputs = {k: load(k) for k in PINS}
    plan = inputs["protocol"]
    panels = {**inputs["panels"], **inputs["transfer_panels"]}
    forms = inputs["formats"]
    folder = HERE.parent / "errata"
    current = json.loads((folder / "panel.json").read_bytes())
    masks = {i: letters for s in panels for i, _, _, letters in current["subjects"][s]}
    for p in panels.values():
        for row in p["items"]:
            row.append(masks[row[0]])
    repairs = json.loads((folder / "slots.json").read_bytes())
    if repairs["summary"].get("changed_radius", 0) or repairs["summary"].get("changed_curve", 0):
        raise ValueError("masked frontier drift")
    for key, pair, d, q, alt, _, replacement in repairs["diff"]:
        name, mode = key.split("/")
        if mode in ("none", *plan["languages"]):
            record = inputs["results"][key]
        else:
            group = "primary" if name == "primary" or name in plan["subjects"] else "transfer"
            record = forms[group]["decisions"][name][mode]
        matches = [s for s in record["pairs"][pair]["settings"] if s["d"] == d]
        if len(matches) != 1 or matches[0]["q"] != q or matches[0]["loose"] != alt:
            raise ValueError("incorrect example repair")
        matches[0]["example"] = replacement
    data = dict(
        subjects=dict(primary=plan["subjects"], transfer=inputs["format_protocol"]["new_subjects"]),
        panels=panels,
        forms=forms,
        omit={k: v for k, v in inputs["results"].items() if not k.endswith("/none")},
    )
    encoded = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode("ascii")
    js = (
        f'<script type="application/octet-stream" id="trData">{encoded}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    target = output / "translations"
    target.mkdir(exist_ok=True)
    (target / "TRANSLATIONS.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Один вопрос на шести языках")
        + css
        + "</style><main><noscript>Для расчётов нужен JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.56.0 · MMLU-ProX · Публичные результаты gililior · CC BY 4.0</footer></main></html>"
    )
    return dict(tr_css=css, tr_html=html, tr_js=js)
