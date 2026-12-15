"""Screen first using only old labels, IDs and predictions. Read votes separately."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from reprocheck.adaptive_review import plan_panel
from reprocheck.public_review import encode, require

HERE = Path(__file__).resolve().parent
UP = HERE.parent / "double_release"
sys.path.insert(0, str(UP))
from rebuild import ORDER, PLAN, records  # noqa: E402


def save(name, obj, record):
    path = HERE / (name + ".json")
    data = encode(obj)
    if record:
        with path.open("xb") as f:
            f.write(data)
    require(data == path.read_bytes(), "drift " + name)
    print("MATCH", name, sha256(data).hexdigest(), flush=True)


def make(codes):
    models = ["m" + str(i) for i in range(len(codes[0]))]
    ids = [str(j) for j in range(len(codes))]
    rows = [[j, "A", [code], "AB"] for j, code in zip(ids, codes, strict=True)]
    return dict(
        models=models,
        languages=["original"],
        subjects=dict(block=rows),
        edits=[[j, "~"] for j in ids],
    )


def data(folder, read_votes):
    spec = json.loads((HERE / "transfer_protocol.json").read_bytes())
    require(
        sha256((UP / "protocol.json").read_bytes()).hexdigest() == spec["sha256"], "wrong inputs"
    )
    raw = {Path(f).name: records(folder, f) for f in PLAN["sources"]}
    panels = {}
    flags = {}
    for corpus, name in [("SNLI", "snli"), ("MNLI", "mnli_m")]:
        votes = raw["chaosNLI_" + name + ".jsonl"]
        used = set()
        for split in ("dev", "test"):
            tag = corpus + "_" + split
            models = ["roberta-base_" + str(i) for i in range(3)]
            if corpus == "SNLI":
                models = ["bert-base-uncased_0", "bert-base-uncased_1", *models]
            runs = [raw[tag + "_" + run + ".json"] for run in models]
            ids = set(runs[0])
            require(not used.intersection(ids) and all(ids == set(r) for r in runs), "UID drift")
            used.update(ids)
            order = sorted(
                ids & votes.keys(),
                key=lambda u: (sha256(("rc56/" + tag + "/" + u).encode()).hexdigest(), u),
            )
            codes = []
            bits = []
            for uid in order:
                entries = [r[uid] for r in runs]
                gold = entries[0]["true"]
                require(
                    all(
                        row["true"] == gold
                        and gold in range(3)
                        and row["pred"] in range(3)
                        and row["probs"][row["pred"]] == max(row["probs"])
                        for row in entries
                    ),
                    "prediction",
                )
                old = [0, 2, 1][gold]
                require(votes[uid]["old_label"] == ORDER[old], "old label mismatch")
                codes.append("".join("A" if row["pred"] == gold else "B" for row in entries))
                if read_votes:
                    hist = votes[uid]["label_count"]
                    require(
                        hist == [votes[uid]["label_counter"].get(c, 0) for c in ORDER]
                        and sum(hist) == 100,
                        "ballots",
                    )
                    bits.append(int(hist[old] <= 50))
            panels[tag] = [codes[i : i + 9] for i in range(0, len(codes), 9)]
            if read_votes:
                flags[tag] = [bits[i : i + 9] for i in range(0, len(bits), 9)]
        require(len(votes.keys() - used) == (0 if corpus == "SNLI" else 30), "missed rows")
    return panels, flags


def play(forecast, bits, mode):
    asked = []
    for graph in forecast[mode]:
        i = len(graph) - 1
        while i:
            k, left, right = graph[i]
            require(int(k) not in asked, "repeated decision")
            asked.append(int(k))
            i = right if bits[int(k)] else left
    return asked


def forecast(panels):
    out = {}
    for tag, blocks in panels.items():
        predictions = []
        for block in blocks:
            plan = plan_panel(make(block))
            summary = {
                k: plan[k]
                for k in ["fixed", "expected", "priority_expected", "denominator", "worst"]
            }
            for mode in ["adaptive", "priority"]:
                summary[mode] = [c["trees"][mode] for c in plan["components"]]
            summary["orders"] = [c["priority"] for c in plan["components"]]
            predictions.append(summary)
        out[tag] = predictions
        print(tag, len(predictions), "blocks", sum(map(len, blocks)), "rows", flush=True)
    return out


def evaluate(flags, forecast):
    result = {}
    for tag, blocks in flags.items():
        costs = []
        for row, bits in zip(forecast[tag], blocks, strict=True):
            x = play(row, bits, "adaptive")
            y = play(row, bits, "priority")
            costs.append([len(x), len(y)])
        result[tag] = dict(
            adaptive=sum(x for x, y in costs),
            priority=sum(y for x, y in costs),
            wins=sum(x < y for x, y in costs),
            losses=sum(x > y for x, y in costs),
            ties=sum(x == y for x, y in costs),
            support=sum(r["fixed"] for r in forecast[tag]),
            removed=sum(map(sum, blocks)),
            rows=sum(map(len, blocks)),
        )
        print(tag, result[tag])
    test = [r for k, r in result.items() if k.endswith("_test")]
    a, b = [sum(r[k] for r in test) for k in ("adaptive", "priority")]
    print("test total", a, b, "target", a < b)
    return dict(splits=result, target=a < b, flags=flags)


def main(folder, reveal, record):
    if reveal:
        frozen = json.loads((HERE / "forecast.json").read_bytes())
        require(sha256(encode(frozen)).hexdigest() == FORECAST_PIN, "wrong forecast")
    tables, flags = data(folder, reveal)
    save("batches", tables, record and not reveal)
    if reveal:
        save("observed", evaluate(flags, frozen), record)
    else:
        save("forecast", forecast(tables), record)


FORECAST_PIN = "f70ddef0515a3d0467d9c9361b05a14c7c200bec58021968feddf1b3a28f5644"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--reveal", action="store_true")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    main(args.folder, args.reveal, args.record)
