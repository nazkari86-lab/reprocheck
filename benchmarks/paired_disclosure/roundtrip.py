"""Exercise the public proof issuer and verifier on every complete comparison."""

import argparse
import json
import subprocess
import tempfile
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import median

from evaluate import hc2_tasks, llm_tasks
from fetch import ROOT

from reprocheck.paired_certificate import issue, verify


def encoded(value):
    return json.dumps(value, separators=(",", ":")).encode()


def roundtrip(cohort, tasks, stream=None):
    frozen = json.loads((ROOT / "results" / cohort / "pairs.json").read_text())
    counts = Counter()
    costs = []
    for task in tasks:
        models = sorted(task.data)
        expected = frozen[task.name]
        assert expected["models"] == models
        records = {tuple(r["models"]): r["0.05"] for r in expected["pairs"]}
        for i, j in combinations(range(len(models)), 2):
            if (i, j) not in records:
                assert [models[i], models[j]] in expected["unmatched_labels"]
                continue
            ref = records[i, j]
            scores = bytes(
                2 * a + b for a, b in zip(task.data[models[i]], task.data[models[j]], strict=True)
            )
            context = f"{task.name} / {models[i]} / {models[j]}"
            anchor, witness = issue(scores, "0.05", context)
            report = verify(json.loads(encoded(anchor)), json.loads(encoded(witness)))
            assert report["certified"]["decision"] == ("reject" if ref["reject"] else "retain")
            assert report["minimum_rows"] == ref["minimum"]
            if stream is not None:
                expected = {**report["certified"], "opened": ref["minimum"]}
                stream.write(encoded([anchor, witness, expected]) + b"\n")
            counts["roundtrips"] += 1
            if not witness["rows"]:
                counts["margins_only"] += 1
                continue
            # A compact bitset comparator uses two bits per item and assumes
            # known item order. It has no authentication paths.
            size = len(encoded(witness))
            packed = (2 * len(scores) + 7) // 8
            costs.append((size, packed))
            counts["witness_smaller_than_packed"] += int(size < packed)
            witness["rows"][0][1] ^= 1
            try:
                verify(anchor, witness)
            except ValueError as error:
                if "trusted root" not in str(error):
                    raise
                counts["substitutions_rejected"] += 1
            else:
                raise AssertionError("substituted outcome accepted")
    assert counts["roundtrips"] == sum(len(task["pairs"]) for task in frozen.values())
    return {
        **counts,
        "median_witness_bytes": median(s for s, _ in costs),
        "median_bitset_bytes": median(p for _, p in costs),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--hc2", required=True, type=Path)
    parser.add_argument("--node", type=Path, help="Also check each proof with Node.js 22+")
    args = parser.parse_args()
    spec = json.loads((ROOT / "protocol.json").read_text())
    with tempfile.TemporaryFile() as temp:
        stream = temp if args.node else None
        results = {
            "llm": roundtrip("llm", llm_tasks(spec), stream),
            "hc2": roundtrip("hc2", hc2_tasks(args.hc2), stream),
        }
        if args.node:
            temp.seek(0)
            run = subprocess.run(
                ["node", str(ROOT / "reviewer/check-stream.cjs")],
                stdin=temp,
                capture_output=True,
                check=False,
                text=True,
            )
            if run.returncode:
                raise RuntimeError(run.stderr)
            check = json.loads(run.stdout)
            assert check["verified"] == sum(r["roundtrips"] for r in results.values())
            print(check)
            args.node.parent.mkdir(parents=True, exist_ok=True)
            args.node.write_text(json.dumps(check, indent=2, sort_keys=True) + "\n")
    print(json.dumps(results, indent=2))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
