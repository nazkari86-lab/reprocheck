"""Small, offline explorer. Embed aggregate hits and proof witnesses only."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json

from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "private_coin"


def coin(output):
    def read(name, token):
        raw = (HERE / (name + ".json")).read_bytes()
        if sha256(raw).hexdigest() != token:
            raise ValueError("study drift " + name)
        return json.loads(raw)

    first = read("forecast", "f39dd5a6ac572c1f5cd899ec798ee9cf30cfe9423d0f5ef63ba4dc159f42ad23")
    follow = read(
        "follow_forecast", "58aa12262cb3da5cb532953791356ede6ed23588e8f55bcc523890e303d613c2"
    )
    obs = read("observed", "97599a22d83c310952b492843a520de53be19371f23a9b3576e04308643dc854")
    extra = read(
        "follow_observed", "c8de7997c12feb5883ad592bcfb6df21c13996561d53be825e3c7ed9c4eca34a"
    )
    main = read("results", "a7d68e7d06afd8f2fae32709eaff9edd947c942c4d61169ee2a5f67228839f86")
    reports = read(
        "follow_results", "8f73a6844d60d1642b5bc9a0baf77d09f1cc125c4251cdede5e3a3054dea5ce8"
    )

    def summary(table, actual):
        return {
            k: [
                [p[1], abs(a - b)] for p, (a, b) in zip(t["panels"], actual[k]["hits"], strict=True)
            ]
            for k, t in table.items()
        }

    tests = {"initial": summary(first["tasks"], obs)}
    metrics = {"initial": {"3": main["macro"]}}
    for k, table in follow["pairs"].items():
        tests[k] = summary(
            table, {name: item["pairs"][k] for name, item in extra.items() if k in item["pairs"]}
        )
        metrics[k] = {q: x["macro"] for q, x in reports["pairs"][k].items()}
    if follow["rules"]["3"] != first["rules"]:
        raise ValueError("different primary policy")
    data = dict(study=tests, metrics=metrics, rules=follow["rules"])
    encoded = b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    js = (
        f'<script type="application/octet-stream" id="pcData">{encoded}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    target = output / "coin"
    target.mkdir(exist_ok=True)
    (target / "COIN.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Цена закрытого теста")
        + css
        + "</style><main><noscript>Для пересчёта включите JavaScript.</noscript>"
        + html
        + js
        + "<footer>ReproCheck 0.55.0 · TabRepo AutoML 2024 · Работа без сети</footer></main></html>"
    )
    return dict(coin_css=css, coin_html=html, coin_js=js)
