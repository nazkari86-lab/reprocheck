"""Portable dual-order audit. Build one trace for every policy and judge."""

from base64 import b64encode
import json
from pathlib import Path
import struct
from sealed import HEAD
from reprocheck.swap import POLICIES, schedule, validate

HERE = Path(__file__).resolve().parents[1] / "swap"


def swaps(output, folder=HERE):
    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    data = read("data")
    results = read("results")["judges"]
    uncertainty = read("uncertainty")
    uids = data["uids"]
    payload = dict(uids=uids, judges={})
    for judge, src in data["judges"].items():
        names = src["full"]
        panel = dict(first={m: src["first"][m] for m in names}, weight=3, top=5, uids=uids)
        codes = {m: src["second"][m] for m in names}
        r = results[judge]["main"]
        assert validate(panel) == r["panel_sha256"]
        traces = {}
        for policy in POLICIES:
            seq = []

            def ask(m, i, key=codes, index={m: j for j, m in enumerate(names)}, steps=seq):
                steps.append(index[m] * len(uids) + i)
                return key[m][i]

            result = schedule(panel, policy, ask)
            assert len(seq) == r["costs"][policy] and result["tiers"] == r["tiers"]
            traces[policy] = b64encode(struct.pack(">" + str(len(seq)) + "H", *seq)).decode()
        payload["judges"][judge] = dict(
            names=names,
            first=panel["first"],
            second=codes,
            results=r,
            traces=traces,
            ambiguity=uncertainty[judge],
        )
    text = b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    script = (
        f'<script id="swData" type="application/octet-stream">{text}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    dest = output / "swap"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "SWAP.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Повторная оценка ответов")
        + css
        + "</style><main><noscript>Включите JavaScript для пересчёта.</noscript>"
        + html
        + script
        + "<footer>ReproCheck 0.58.0 · Arena-Hard v0.1 · Обработка в браузере без сети</footer></main></html>"
    )
    return dict(sw_css=css, sw_html=html, sw_js=script)
