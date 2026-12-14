"""Try to break each top-five proof, with and without an external fingerprint."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from reader import read, inputs, certify, check


def exercise(root, name, app):
    scores, changes, private, public = [
        root / (name + kind + ".csv") for kind in ("", "-edits", "-full", "-proof")
    ]
    opened = public.read_bytes()
    original = read(root, name, 5, None)
    check(original["minimum_proved"], "open bound")
    pin = original["sha256"]
    files = [scores.read_bytes(), changes.read_bytes(), opened]
    _, fixed, widths, grades = inputs(*files)
    for cell in grades:
        subset = grades.copy()
        del subset[cell]
        check(certify(fixed, widths, subset, 5) == (None, None), "redundant cell")
    print("PASS indispensable", name, len(grades))
    rows = opened.splitlines(keepends=True)
    # Swapping two grades leaves the values intact, yet the pin must fail.
    swapped = b"".join([rows[0], rows[2], rows[1], *rows[3:]])
    mutations = [
        (0, files[0] + b"\n", None),
        (1, files[1] + files[1].splitlines(keepends=True)[1], None),
        (2, opened + rows[1], None),
        (2, b"".join(rows[:-1]), None),
        (2, swapped, pin),
    ]
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for index, data, stamp in mutations:
            for j, path in enumerate([scores, changes, public]):
                (folder / path.name).write_bytes(data if index == j else files[j])
            try:
                read(folder, name, 5, stamp)
            except ValueError:
                print("REJECT", name, index, "pin" if stamp else "content")
            else:
                raise ValueError("accepted damaged proof")
        if app is None:
            return
        base = [app, "order-repair", "--scores", scores, "--changes", changes, "--top", "5"]

        def command(*extra):
            return json.loads(subprocess.check_output([*base, *extra]))

        empty = command()
        check(empty["status"] == "undetermined", "empty")
        target = folder / "subset.csv"
        full = command("--updates", private, "--publish", target)
        check(target.read_bytes() == opened and full["published"]["sha256"] == pin, "issuance")
        result = command("--updates", target, "--sha256", pin)
        check(
            result["status"] == "certified"
            and result["certified_order"] == original["ordered_groups"] == full["certified_order"],
            "wrong order",
        )
        check(
            result["public_lower_bound"]
            == result["disclosed"]
            == full["published"]["minimum_cells"]
            == original["opened"],
            "wrong cost",
        )
        target.write_bytes(b"".join(rows[:-1]))
        check(command("--updates", target)["status"] == "undetermined", "missing grade")
        target.write_bytes(swapped)
        check(command("--updates", target)["status"] == "certified", "valid permutation")
        failed = subprocess.run([*base, "--updates", target, "--sha256", pin], capture_output=True)
        check(failed.returncode == 2 and b"changed" in failed.stderr, "pin bypass")
        print("PASS installed order-repair", name, len(grades), pin, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--app", type=Path)
    opts = p.parse_args()
    for name in ("initial", "later", "redux"):
        exercise(opts.folder, name, opts.app)
