"""Build a local, self-contained browser reader from a real CLI-issued example."""

from __future__ import annotations

import argparse
import base64
import csv
import json
from pathlib import Path

import pyarrow.parquet as pq
from fetch import ROOT, SOURCES, digest
from jinja2 import Environment, FileSystemLoader
from sealed import fragment
from double import double_fragment
from planner import planning
from stopping import stopping
from ceiling import ceiling
from gap import gap
from coin import coin
from whole import whole
from winner import winner
from translations import translations
from errata_reader import errata
from review_tree import review_tree
from guard_reader import guard
from swap_reader import swaps
from weight_reader import weights

from reprocheck.paired import exact_p
from reprocheck.paired_certificate import read_partial, verify
from reprocheck.table_match import match

BOOLQ = ("Llama-3.3-70B-Instruct", "o1-mini_2024-09-12")
GSM = ("Mixtral-8x7B-Instruct-v0.1", "meta-llama_Llama-2-70b-chat-hf")


def columns(task, models):
    name = f"scores/{task}.parquet"
    lock = json.loads((ROOT / "sources.lock.json").read_text())
    path = SOURCES / name
    if digest(path) != lock[name]:
        raise ValueError("Source mismatch")
    data = pq.read_table(path).to_pydict()
    for i in sorted(range(len(data["item_key"])), key=data["item_key"].__getitem__):
        yield tuple("?" if data[k][i] is None else str(int(data[k][i])) for k in models)


def scoring_examples():
    source = json.loads((ROOT / "results/format_check.json").read_text())["gsm8k"]
    matrix = pq.read_table(SOURCES / "scores/gsm8k.parquet").to_pydict()
    ids = matrix.pop("item_key")
    changes = {(r["model"], r["item"]): r for r in source["equivalent_zeros"]}
    examples = []
    for case in source["effects"]["cases"]:
        if "decision" not in case["changed"]:
            continue
        a, b = case["models"]
        counts = [0] * 4
        edits = []
        for key, x, y in zip(ids, matrix[a], matrix[b], strict=True):
            code = int(2 * x + y)
            counts[code] += 1
            for side, model in (("A", a), ("B", b)):
                if (model, key) in changes:
                    r = changes[model, key]
                    edits.append([key, side, r["label"], r["cleaned_response"]])
        new = counts.copy()
        for key, x, y in zip(ids, matrix[a], matrix[b], strict=True):
            old = int(2 * x + y)
            new[old] -= 1
            new[old | (2 if (a, key) in changes else 0) | int((b, key) in changes)] += 1
        for table, state in ((counts, "original"), (new, "alternative")):
            assert abs(float(exact_p(*table[1:3])) - case[state]["p"]) < 1e-12
            assert table[2] - table[1] == case[state]["gap"]
        examples.append({"models": [a, b], "before": counts, "after": new, "edits": edits})
    assert len(examples) == 11
    return examples


def joint_evidence():
    results = ROOT.parent / "grading_invariance/results"
    table = json.loads((results / "clarifications.json").read_text())
    summary = json.loads((results / "joint.json").read_text())
    rows = json.loads((results / "joint-pairs.json").read_text())
    review = json.loads((results / "review.json").read_text())
    data = {"groups": summary["groups"]}
    for mode in ("individual", "holm"):
        sub = table[mode]
        assert len(sub["columns"]) < 31
        subset = [rows[i] for i in sub["columns"]]
        rules = [
            [r["models"], r["observed_holm"] if mode == "holm" else r["observed_p"] <= 0.05]
            for r in subset
        ]
        data[mode] = {
            "changes": sub["difference_masks"],
            "clarify": sub["minimum_reveal_masks"],
            "example": summary[mode]["most_change_assignment"],
            "pairs": rules,
            "review": review[mode],
        }
        assert len(sub["difference_masks"]) == 1024
    return data


def vision_evidence():
    results = ROOT.parent / "certificate_cost/results"
    data = {
        key: json.loads((results / (key + ".json")).read_text())
        for key in ("alignment", "diagnostics", "exact", "shared", "stress", "summary")
    }
    data["rankings"] = {}
    data["public"] = json.loads((ROOT.parent / "public_proof/results/summary.json").read_bytes())
    for key in data["summary"]:
        source = json.loads((results / (key + ".json")).read_text())
        data["rankings"][key] = [source["values"][j] for j in source["ranked"][:400]]
        assert (
            sum(row[6] != row[7] for row in data["rankings"][key])
            == data["summary"][key]["changed"]["count"]
        )
    return data


def external_evidence():
    results = ROOT.parent / "key_audit/results"
    summary = json.loads((results / "summary.json").read_text())
    random = json.loads((results / "random.json").read_text())
    stability = json.loads((results / "stability.json").read_text())
    primary = summary["drop"]["methods"]
    assert len(random) == 32 and summary["pairs"] == 861
    assert primary["impact"][3]["gap_error"] == 2976
    controls = [
        {
            key: sum(row[i][key] for row in random) / len(random)
            for key in ("hits", "gap_error", "captured_events")
        }
        for i in range(len(summary["percent"]))
    ]
    protected = {}
    for name, series in stability.items():
        protected[name] = []
        for entry in series:
            histogram = entry["minimum_exclusions"]
            running = summary["pairs"]
            values = []
            for limit in range(107):
                running -= histogram.get(str(limit), 0)
                values.append(running)
            assert values[entry["remaining"]] == entry["protected_at_actual_count"]
            protected[name].append(values)
    return {
        "percent": summary["percent"],
        "primary": primary,
        "random": controls,
        "protected": protected,
    }


def key_sets(output: Path):
    studies = ROOT.parent / "key_sets"
    panels = json.loads((studies / "panels.json").read_bytes())
    diagnostic = json.loads((studies / "one.json").read_bytes())
    return {
        name: {
            "panel": data["panel"],
            "reference": data["reference"],
            "methods": {
                mode: json.loads((output / "keys-example" / name / (mode + ".json")).read_bytes())
                for mode in diagnostic[name]
            },
        }
        for name, data in panels.items()
    }


def write(output: Path):
    demo = output / "boolq"
    anchor, witness = [
        json.loads((demo / f"{file}.json").read_text()) for file in ("anchor", "witness")
    ]
    with (demo / "scores.csv").open() as handle:
        items = list(csv.DictReader(handle))
    assert [(r["correct_a"], r["correct_b"]) for r in items] == list(columns("boolq", BOOLQ))
    assert verify(anchor, witness)["minimum_rows"] == 5
    assert (anchor["n"], anchor["a"], anchor["b"], anchor["alpha"]) == (1000, 894, 863, "0.05")
    ordered = sorted(items, key=lambda r: r["item_id"])
    assert all(
        code == 0 and ordered[i]["correct_a"] == ordered[i]["correct_b"] == "0"
        for i, code, _ in witness["rows"]
    )
    missing_path = output / "gsm8k.csv"
    with missing_path.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", "correct_a", "correct_b"])
        for i, pair in enumerate(columns("gsm8k", GSM)):
            writer.writerow([f"item-{i:04d}", *pair])
    partial = read_partial(missing_path)
    limits = partial.analyze("0.05")
    assert limits["decision"] == "undetermined" and limits["missing_pairs"] == 88
    assert (partial.a_only, partial.b_only, partial.possible_b) == (194, 142, 65)
    missing = {
        "a": partial.a_only,
        "b": partial.b_only,
        "possibleB": partial.possible_b,
        "complete_p": float(exact_p(partial.a_only, partial.b_only)),
        "limits": limits,
    }
    (output / "gsm8k.json").write_text(json.dumps(missing, indent=2) + "\n")
    cases = json.loads((ROOT / "results/format_check.json").read_text())["gsm8k"]["same_answer"]
    assert len(cases) == 10
    with (output / "same-answer.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", "model_id", "cleaned_response", "label", "score"])
        for case in cases:
            for score, name in enumerate(("zero", "one")):
                for model in case[name]["models"]:
                    writer.writerow(
                        [case["item"], model, case["answer"], case[name]["label"], score]
                    )
    evidence = json.dumps(
        {
            "anchor": anchor,
            "witness": witness,
            "missing": missing,
            "scoring": scoring_examples(),
            "joint": joint_evidence(),
            "external": external_evidence(),
            "vision": vision_evidence(),
            "lineage": lineage_evidence(),
            "linkage": linkage_evidence(),
            "keysets": key_sets(output),
            "rekey": {
                name: json.loads((ROOT.parent / "rekey" / f"{name}.json").read_bytes())
                for name in ("fixtures", "report", "supplement-results")
            },
            "live": {
                name: json.loads((ROOT.parent / "live_rank" / f"{name}.json").read_bytes())
                for name in ("fixtures", "online", "bounds", "sensitivity", "costs", "trimmed")
            },
            "ordered": {
                name: json.loads((ROOT.parent / "shared_order" / f"{name}.json").read_bytes())
                for name in ("summary", "stages", "ties", "optima")
            },
            "reassessment": {
                key: json.loads(
                    (ROOT.parent / "reassessment/results" / (key + ".json")).read_bytes()
                )
                for key in ("summary", "diagnostic", "correction", "directions", "rank")
            },
            "risk": {
                name: json.loads((ROOT.parent / "review_risk" / f"{name}.json").read_text())
                for name in ("summary", "trials", "crosscheck", "followup")
            },
            "risk_names": json.loads((ROOT.parent / "key_audit/order.lock.json").read_text())[
                "targets"
            ],
            "matched": [
                [
                    c["item"],
                    c["answer"],
                    c["zero"]["label"],
                    len(c["zero"]["models"]),
                    len(c["one"]["models"]),
                ]
                for c in cases
            ],
        }
    )
    reader = ROOT / "reviewer"
    env = Environment(loader=FileSystemLoader(reader), autoescape=True)
    html = env.get_template("reader.html").render(
        **fragment(output),
        **double_fragment(output),
        **planning(output),
        **stopping(output),
        **ceiling(output),
        **gap(output),
        **coin(output),
        **whole(output),
        **winner(output),
        **translations(output),
        **errata(output),
        **review_tree(output),
        **guard(output),
        **weights(output),
        **swaps(output),
        encoded=base64.b64encode(evidence.encode()).decode(),
        verifier=(reader / "check.js").read_text(),
        logic=(reader / "demo.js").read_text(),
        review=(reader / "review.js").read_text(),
        external=(reader / "external.js").read_text(),
        risk=(reader / "risk.js").read_text(),
        vision=(reader / "vision.js").read_text(),
        public=(reader / "public.js").read_text(),
        classes=(reader / "classes.js").read_text(),
        linkage=(reader / "linkage.js").read_text(),
        ranking=(reader / "ranking.js").read_text(),
        live=(reader / "live.js").read_text(),
        rekey=(reader / "rekey.js").read_text(),
        keysets=(reader / "keysets.js").read_text(),
        digest=anchor["certificate_sha256"],
    )
    (output / "OPEN.html").write_text(html, encoding="utf-8")


def linkage_evidence():
    folder = ROOT.parent / "linkage/results"
    return {
        name: json.loads((folder / f"{name}.json").read_bytes())
        for name in ("summary", "recovery", "endpoints")
    }


def lineage_evidence():
    folder = ROOT.parent / "codebook/results"
    data = {
        k: json.loads((folder / f"{k}.json").read_bytes())
        for k in ("comparison", "stress", "multiplicity")
    }
    for name in ("left", "right"):
        with (ROOT.parents[1] / f"examples/match-{name}.csv").open() as f:
            rows = csv.reader(f)
            next(rows)
            data[name] = [list(map(int, row)) for row in rows]
    facts, proof = match(list(zip(*data["left"])), list(zip(*data["right"])))
    if not proof or facts["verified_cells"] != 40:
        raise ValueError("missing demo correspondence")
    data["example"] = proof
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "directory", type=Path, help="Contains boolq/{scores.csv,anchor.json,witness.json}"
    )
    write(parser.parse_args().directory)
