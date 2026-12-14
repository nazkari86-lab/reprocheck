"""Exercise the installed CLI and the standalone readers using only public inputs."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from compare import compare, load
from reader import check, read

HERE = Path(__file__).resolve().parent


def trial(app, folder):
    def call(panel, opts, top=5, pin=None, reject=None):
        args = [
            str(app),
            "order-keys",
            "--panel",
            str(panel),
            "--options",
            str(opts),
            "--top",
            str(top),
        ]
        if pin:
            args.extend(["--sha256", pin])
        p = subprocess.run(args, capture_output=True, text=True, check=False)
        if reject:
            check(p.returncode != 0 and "Traceback" not in p.stderr and not p.stdout, p.stderr)
            try:
                read(panel, opts, top, pin)
            except ValueError:
                print("REJECT", reject, flush=True)
                return None
            raise ValueError("reader accepted " + reject)
        check(p.returncode == 0, p.stderr)
        return json.loads(p.stdout)

    table = load(HERE / "composition.json")
    n = combos = 0
    for name, block in table.items():
        path = folder / name
        f = path / "panel.json"
        panel = load(f)
        documents = {}
        cases = block["intersections"]
        for mode, entry in cases.items():
            if "+" in mode:
                continue
            opts = path / (mode + ".json")
            documents[mode] = load(opts)
            reader = read(f, opts, 5, None)
            pin = reader["sha256"]
            result = call(f, opts, pin=pin)
            check(result["status"] == "certified" and result["sha256"] == pin, "CLI pin")
            check(result["order"] == reader["order"], "ranking")
            check(
                sorted(result["fixed_keys"]) == reader["fixed"]
                and len(reader["fixed"]) == entry["fixed"],
                "fixed",
            )
            check(result["possible_keys"] == entry["worlds"] == reader["worlds"], "count")
            print("PASS installed", name, mode, pin, flush=True)
            n += 1
        for key, expected in cases.items():
            if "+" not in key:
                continue
            items = key.split("+")
            merged = compare(panel, [documents[j] for j in reversed(items)], 5)
            check(merged["together"] == expected, "combined")
            combos += 1
    examples = HERE.parents[1] / "examples"
    f = examples / "key-panel.json"
    check(call(f, examples / "key-joint.json", top=1)["order"] == [["North", "West"]], "tie")
    changed = call(f, examples / "key-independent.json", top=1)
    check(
        changed["status"] == "undetermined"
        and changed["counterexample"]["order"] != changed["counterexample"]["alternative"],
        "missing witness",
    )
    path = folder / "human-4070"
    f, opts = path / "panel.json", path / "linked.json"
    pin = read(f, opts, 5, None)["sha256"]
    call(f, opts, top=1, pin=pin, reject="changed cutoff")
    call(f, path / "joint.json", pin=pin, reject="changed publication")
    call(f, opts, pin="0" * 64, reject="changed digest")
    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp) / "mutated.json"
        for kind in [
            "missing block",
            "old class",
            "duplicate choice",
            "duplicate block",
            "duplicate field",
        ]:
            doc = load(opts)
            blocks = doc["blocks"]
            if kind == "missing block":
                blocks.pop()
            elif kind == "old class":
                i = blocks[0]["items"][0]
                blocks[0]["options"][0][0] = next(
                    old for item, old, _ in load(f)["rows"] if item == i
                )
            elif kind == "duplicate choice":
                blocks[0]["options"].append(blocks[0]["options"][0])
            elif kind == "duplicate block":
                blocks.append(blocks[0])
            data = json.dumps(doc)
            if kind == "duplicate field":
                data = '{"blocks":[],' + data[1:]
            g.write_text(data)
            call(f, g, reject=kind)
    check(n == 25 and combos == 81, "coverage")
    print("PASS", n, "views,", combos, "intersections, tie and counterexample")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--app", type=Path, required=True)
    args = ap.parse_args()
    trial(args.app.resolve(), args.folder)
