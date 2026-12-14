"""Render a self-contained reviewer view from the same inputs as the verifier."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from .paired_certificate import check_anchor, summarize, verify


def _download(data: dict) -> str:
    return base64.b64encode(json.dumps(data, ensure_ascii=False).encode()).decode("ascii")


def render_comparison(anchor: dict, witness: dict) -> str:
    report = verify(anchor, witness)
    margins = check_anchor(anchor)
    cost = report["minimum_rows"]
    steps = []
    for count in sorted({0, max(0, cost - 1), cost}):
        codes = [row[1] for row in witness["rows"][:count]]
        seen = (codes.count(0), codes.count(1), codes.count(2), codes.count(3))
        state = summarize(margins, report["alpha"], seen)
        state["count"] = count
        steps.append(state)
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True)
    template = env.get_template("comparison.html")
    return template.render(
        report=report,
        steps=steps,
        anchor=_download(anchor),
        witness=_download(witness),
        checksum=anchor["certificate_sha256"],
        outcomes=("both wrong", "only B correct", "only A correct", "both correct"),
        decisions={
            "undetermined": "Both decisions are possible",
            "reject": "The test rejects equal accuracy",
            "retain": "The test cannot reject equal accuracy",
        },
    )
