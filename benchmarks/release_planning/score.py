"""Score only after committing to the table-only distributions and choices."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from forecast import HERE, PLAN, restore, tables
from reprocheck.batch_order import rank
from reprocheck.public_review import require, encode
from reprocheck.release_planner import PRIORS, prefix


def normalize(raw, table):
    records = []
    for (_, old, pred), label in zip(raw["panel"]["rows"], raw["reference"], strict=True):
        code = sorted({0, 1, 2} - {old}) + [old]
        records.append(([code.index(x) for x in pred], code.index(label)))
    records.sort(key=lambda r: r[0])
    require(
        [[str(i), 2, p] for i, (p, _) in enumerate(records)] == table["rows"],
        "changed public responses",
    )
    require(
        table["models"] == raw["panel"]["models"]
        and table["fixed"] == [raw["tables"][t]["fixed"] for t in "AB"],
        "public inputs",
    )
    labels = [z for _, z in records]
    require(set(labels) <= {0, 1}, "invalid decision")
    return labels


def actual_order(raw):
    def positions(t):
        groups = t["order"]
        require(groups == rank(t["updated"], len(t["fixed"])), "unexpected order")
        return tuple(sum(s > x for s in t["updated"]) for x in t["updated"])

    return positions(raw["tables"]["A"]), positions(raw["tables"]["B"])


def posterior(channel, prior, cuts, observed):
    # No revised labels, scores or vote counts enter this function.
    dist = channel.aggregate(prior, tuple(cuts))
    require(observed in dist, "unattainable ranking")
    return channel.marginals(prior, dist[observed])


def compare(before, after, labels):
    twice0 = twice1 = 0
    loss0 = loss1 = Fraction()
    cases = {
        key: 0
        for key in [
            "right_to_wrong",
            "wrong_to_right",
            "tie_to_right",
            "tie_to_wrong",
            "right_to_tie",
            "wrong_to_tie",
        ]
    }
    for x, y, label in zip(before, after, labels, strict=True):

        def credit(z):
            q = z if label else 1 - z
            return int(q >= Fraction(1, 2)) + int(q > Fraction(1, 2))

        a, b = credit(x), credit(y)
        twice0 += a
        twice1 += b
        if a != b:
            kinds = ["wrong", "tie", "right"]
            cases[kinds[a] + "_to_" + kinds[b]] += 1
        loss0 += (x - label) ** 2
        loss1 += (y - label) ** 2
    n = len(labels)
    return dict(
        prior_hits=twice0 / 2,
        after_hits=twice1 / 2,
        delta=(twice1 - twice0) / 2,
        changes=cases,
        brier_before=str(loss0 / n),
        brier_after=str(loss1 / n),
        loss_reduction=str((loss0 - loss1) / n),
        forced=sum(t in (0, 1) for t in after),
        probabilities_sha256=sha256(encode({"p": [str(t) for t in after]})).hexdigest(),
    )


def evaluate(name, table, raw, c, plan):
    answer = normalize(raw, table)
    observed = actual_order(raw)
    m = c.models - 1
    cuts = {
        "full": [m, m],
        "winners": [1, 1],
        "only_A": [m, 0],
        "only_B": [0, m],
        "recommended": plan["recommended"],
        "expected_only": plan["expected_only"],
    }
    results = {}
    for p in PRIORS:
        baseline = posterior(c, p, (0, 0), prefix(observed, (0, 0)))
        require(
            baseline
            == [
                Fraction(1, 2)
                if p == "uniform"
                else Fraction(1 + vs.count(1), 2 + vs.count(0) + vs.count(1))
                for _, _, vs in table["rows"]
            ],
            "baseline",
        )
        rows = {}
        for k, depth in cuts.items():
            visible = prefix(observed, tuple(depth))
            updated = posterior(c, p, depth, visible)
            rows[k] = compare(baseline, updated, answer)
        results[p] = rows
        x = rows["full"]
        print(
            name,
            p,
            x["prior_hits"],
            x["after_hits"],
            "delta",
            x["delta"],
            "Brier reduction",
            round(float(Fraction(x["loss_reduction"])), 8),
            x["changes"],
            flush=True,
        )
    return dict(cuts=cuts, ranking=observed, results=results)


def run(folder, panels):
    forecasts = json.loads((HERE / "predictions.json").read_bytes())
    data = panels.read_bytes()
    require(sha256(data).hexdigest() == PLAN["raw_reconstruction_sha256"], "reference drift")
    raw = json.loads(data)
    results = {}
    for name, table in tables().items():
        cached = forecasts[name]
        results[name] = evaluate(
            name, table, raw[name], restore(folder, name, cached), cached["forecast"]
        )
    passed = all(
        results[name]["results"]["votes"]["full"]["delta"] > 0
        for name in ["MNLI_test", "SNLI_test"]
    )
    return dict(both_positive=passed, splits=results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("panels", type=Path)
    ap.add_argument("--create", action="store_true")
    opt = ap.parse_args()
    values = run(opt.folder, opt.panels)
    content = (json.dumps(values, sort_keys=True, indent=2) + "\n").encode()
    path = HERE / "observed.json"
    if opt.create:
        with path.open("xb") as f:
            f.write(content)
    require(content == path.read_bytes(), "realized outcome drift")
    print("MATCH", sha256(content).hexdigest(), "both positive", values["both_positive"])
