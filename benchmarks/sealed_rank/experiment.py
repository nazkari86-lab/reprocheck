"""Issue fresh proofs in a new directory. Keep holder files outside the export."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "key_sets"


def dump(path, x):
    with path.open("xb") as f:
        f.write((json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n").encode())


def invoke(*args):
    start = perf_counter_ns()
    p = run(list(map(str, args)), capture_output=True, text=True, check=True)
    return p.stdout.strip(), (perf_counter_ns() - start) / 1_000_000


def issue(app, out):
    out.mkdir(parents=True, exist_ok=False)
    sources = json.loads((STUDY / "panels.json").read_bytes())
    centers = json.loads((HERE / "centers.json").read_bytes())
    times = {}
    manifest = {}
    for name, data in sources.items():
        path = out / name
        path.mkdir()
        with TemporaryDirectory() as scratch:
            ref, secret = [Path(scratch) / f for f in ["reference", "opening"]]
            panel, anchor = path / "panel.json", path / "anchor.json"
            dump(panel, data["panel"])
            dump(ref, {"labels": data["reference"]})
            dump(path / "center.json", {"center": centers[name]["center"]})
            pin, ms = invoke(app, "enroll", panel, ref, anchor, secret)
            if pin != sha256(anchor.read_bytes()).hexdigest():
                raise ValueError("pin")
            manifest[name] = pin
            times[name] = {"enroll_ms": ms}
            for k in [5, 1, 10]:
                for mode in ["direct", "pruned"]:
                    tag = f"{mode}-{k}"
                    report = path / f"{tag}.json"
                    _, ms = invoke(app, "issue", panel, anchor, secret, k, mode, report)
                    times[name][tag] = {"issue_ms": ms}
        # The private opening and reference file no longer exist here.
        for k in [5, 1, 10]:
            for mode in ["direct", "pruned"]:
                tag = f"{mode}-{k}"
                v, ms = invoke(app, "verify", panel, anchor, pin, k, path / f"{tag}.json")
                result = json.loads(v)
                times[name][tag]["verify_ms"] = ms
                print(
                    name, tag, len(result["plan"]["edges"]), result["rank_proof_bytes"], flush=True
                )
    dump(out / "pins.json", manifest)
    dump(out / "timings.json", times)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    issue(args.app.resolve(), args.out)
