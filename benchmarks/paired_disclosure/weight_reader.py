"""Render offline exact tick lookups, checks and exportable transcripts."""

from base64 import b64encode
from fractions import Fraction
import json
from pathlib import Path
import re
import struct

from reprocheck import weight as w
from reprocheck import swap
from sealed import HEAD

HERE = Path(__file__).resolve().parents[1] / "weight"


def parse(s):
    if "sqrt" not in s:
        return w.rational(Fraction(s))
    match = re.fullmatch(r"\((-?\d+)([-+])sqrt\((\d+)\)\)/(\d+)", s)
    b, op, r, d = match.groups()
    return w.Point(int(b), int(d), int(r), 1 if op == "+" else -1)


def weights(output):
    def read(path):
        return json.loads(path.read_bytes())

    old = read(HERE.parent / "swap/data.json")
    data = read(HERE / "v2.json")
    data.update({"v0.1/" + tag: dict(d, uids=old["uids"]) for tag, d in old["judges"].items()})
    results = read(HERE / "results.json")["panels"]
    toy = read(HERE / "toy.json")
    results["toy"] = toy["result"]
    data["toy"] = toy["data"]
    repairs = read(HERE / "repair.json")
    payload = {}
    for tag, src in data.items():
        r = results[tag]
        uids = src["uids"]
        panel = dict(uids=uids, first=src["first"], weight=3, top=1 if tag == "toy" else 5)
        digest = swap.validate(panel)
        report = w.audit(panel, reverse=dict(panel_sha256=digest, second=src["second"]))
        assert report["events"] == r["events"] and report["total_calls"] == r["loss"]["count"]
        names = list(panel["first"])
        idx = {v: i for i, v in enumerate(uids)}
        log = [names.index(m) * len(uids) + idx[u] for m, u, _ in report["session"]["replies"]]
        trace = b64encode(struct.pack(">" + str(len(log)) + "I", *log)).decode()
        events = r["events"]
        flags = r["missing"]["events"]

        def locate(x, items):
            for j, event in enumerate(items):
                at = parse(event["weight"])
                if x == at:
                    return 2 * j
                if x < at:
                    return 2 * j - 1
            raise ValueError("uncovered weight")

        def index(t):
            return w.rational(Fraction(t, 1000))

        def ticks(items):
            # Odd indexes select the open interval following the event.
            return [locate(index(i), items) for i in range(1000, 3001)]

        payload[tag] = dict(
            panel=panel,
            stamp=digest,
            second=src["second"],
            names=names,
            trace=trace,
            cost=r["loss"]["count"],
            neutral=r["neutral"]["count"],
            union=r["union"],
            repair=repairs.get(tag),
            extra=r["extra"]["count"],
            full=r["full"],
            events=events,
            missing=r["missing"],
            grid=ticks(events),
            safety=ticks(flags),
            marks=[
                dict(
                    x=parse(e["weight"]).floor(60) / 2**60, status=locate(parse(e["weight"]), flags)
                )
                for e in events
            ],
        )
    text = b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    css = (HERE / "reader.css").read_text()
    html = (HERE / "reader.html").read_text()
    script = (
        f'<script id="rcWgtData" type="application/octet-stream">{text}</script><script>'
        + (HERE / "reader.js").read_text()
        + "</script>"
    )
    dest = output / "weight"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "WEIGHT.html").write_text(
        HEAD.replace("Проверка рейтинга без ключа", "Как меняются места моделей")
        + css
        + "</style><main><noscript>Включите JavaScript.</noscript>"
        + html
        + script
        + "<footer>ReproCheck 0.59.0 · Arena-Hard v2.0 и v0.1 · Можно работать без сети</footer></main></html>"
    )
    return dict(wt_css=css, wt_html=html, wt_js=script)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build an offline weight/WEIGHT.html")
    parser.add_argument("output", type=Path)
    weights(parser.parse_args().output)
