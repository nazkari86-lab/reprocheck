"""Embed the fixed whole-dataset comparison into both offline readers."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "whole_test"
PINS = {
    "auc": "e04c0f587947e008735547bfa8a35d6c41c213c1b3f99449c4dc1d1f25322e19",
    "forecast": "38f0b338b4b99977fc176249659cb818de8a615f40b750286ecb887d7cf3a886",
    "inputs": "7305e27149ca83228755301bf0bd1ac11871a34d61226534f9d050455ed08a41",
    "observed": "20500aab954c512cf19c4e447bff5eff4b9dd32711fdd1025f430941475fc43d",
    "protocol": "b95e45335601b14cdfe015c24f928ee4147085206e468542faf0a35920dbf235",
    "results": "3f13825b328315abadceceb6fce279290166b5261227b0fda7206b6856e5c616",
    "whole_test": "5045619fb3b6a0f972422c67bace32d13a91911f49316ef3ec613a256242ba95",
    "challenge": "8a4fed3f47ee55bbd8b61f8ce209072bf4befa10483d3a4454675be35fed4225",
    "locked_profiles": "c92f591a8b030fc470fe01f06f76322e8ee47285408d2cc5637c73621c9f72f5",
}


def whole(output):
    def load(name):
        path = HERE / (name + ".json")
        if name == "whole_test":
            path = HERE.parents[1] / "src/reprocheck/whole_test.json"
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != PINS[name]:
            raise ValueError("whole-test study changed: " + name)
        return json.loads(raw)

    records = {k: load(k) for k in PINS}
    plan = records["protocol"]
    data = dict(
        pairs=plan["pairs"],
        forecasts=records["forecast"]["tasks"],
        scores=records["observed"],
        profiles=records["whole_test"],
        reference=records["results"]["pairs"],
        challenge=records["challenge"],
    )
    encoded = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode("ascii")
    js = (
        f'<script type="application/octet-stream" id="wtData">{encoded}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    target = output / "whole"
    target.mkdir(exist_ok=True)
    (target / "WHOLE.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Один результат на весь тест")
        + css
        + "</style><main><noscript>Для пересчёта включите JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.55.0 · TabRepo · Расчёты на этом устройстве</footer></main></html>"
    )
    return dict(whole_css=css, whole_html=html, whole_js=js)
