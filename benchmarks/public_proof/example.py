"""Produce a small weighted proof with an exactly attainable joint lower bound."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from reprocheck.public_review import PRICE, encode, publish, require, verify_public


def example(out):
    out.mkdir(parents=True, exist_ok=False)
    scores = out / "scores.csv"
    scores.write_bytes(
        (
            "item_id,A,B,C\n"
            + "".join(f"q{i},0,{int(i < 6)},{int(i < 2 or 6 <= i < 10)}\n" for i in range(12))
        ).encode()
    )
    bundle = out / "bundle"
    with TemporaryDirectory() as tmp:
        labels = Path(tmp) / "flags.csv"
        labels.write_text("item_id,exclude\n" + "".join(f"q{i},0\n" for i in range(12)))
        pin = publish(scores, labels, 3, "Учебный пример с пересечением двух групп", bundle)[
            "sha256"
        ]
    (out / "anchor.sha256").write_bytes((pin + "\n").encode())
    # A loses both comparisons 0 to 6. B and C disagree on 4 vs 4.
    # Price the first two right-side demands at one per retained win.
    prices = out / "prices.json"
    prices.write_bytes(
        encode({"schema": PRICE, "pin": pin, "terms": [[0, 1, 1, 0, 1], [1, 1, 1, 0, 1]]})
    )
    plain = verify_public(scores, bundle, pin)
    joint = verify_public(scores, bundle, pin, prices)
    require(plain["public_lower"] == 6 and plain["verified_minimum"] is None, "bad single bound")
    require(joint["verified_minimum"] == joint["revealed"] == 10, "bad joint bound")
    print("PASS single 6, joint 10, verified minimum 10 of 12", pin)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    example(ap.parse_args().out)
