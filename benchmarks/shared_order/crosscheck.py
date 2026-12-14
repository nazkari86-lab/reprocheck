"""Challenge the installed CLI and a standalone stdlib reader on the released panel."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(app, folder, pin, audit, expected):
    scores = folder / "scores.csv"
    order = folder / "order"
    program = Path(__file__).with_name("check_public.py")
    cli = [app, "order-verify", "--scores", scores, "--folder", order, "--sha256", pin]
    reader = [sys.executable, "-I", "-B", "-S", program, "--folder", folder, "--sha256", pin]
    if audit:
        cli += ["--audit"]
        reader += ["--supplement", order / "audit.json"]
    left, right = [subprocess.run(x, capture_output=True, text=True) for x in (cli, reader)]
    if not expected:
        require(
            left.returncode == 2 and right.returncode != 0 and "ValueError" in right.stderr,
            "expected both readers to reject",
        )
        return
    require(not left.returncode and not right.returncode, left.stderr + right.stderr)
    a, b = json.loads(left.stdout), json.loads(right.stdout)
    require(
        [v[0] for v in a["ranking"]] == b["order"] and len(a["claims"]) == b["inequalities"] == 41,
        "order",
    )
    require(
        a["cost"] == b["opened"] == 836
        and a["audit_rows"] == b["additional"] == (107 if audit else 0),
        "price",
    )
    require(a["shared_lower"] == b["lower"] == (836 if audit else 816), "minimum")
    require(a["minimum_certified"] == b["minimum_proved"] == audit, "status")
    print("PASS", b["opened"], b["additional"], b["lower"], flush=True)


def challenge(app, folder, pin):
    for audit in (False, True):
        check(app, folder, pin, audit, True)
    tasks = (
        "pin",
        "matrix",
        "flag",
        "path",
        "duplicate",
        "price",
        "lost_row",
        "supplement",
        "reuse",
    )
    for task in tasks:
        with TemporaryDirectory() as d:
            dest = Path(d) / "changed"
            shutil.copytree(folder, dest)
            primary = dest / "order" / "proof.json"
            aux = dest / "order" / "audit.json"
            path = aux if task == "supplement" else primary
            data = json.loads(path.read_bytes())
            key = pin
            if task == "pin":
                key = "0" * 64
            elif task == "matrix":
                table = dest / "scores.csv"
                lines = table.read_bytes().splitlines(keepends=True)
                lines[1] = lines[1][:-2] + (b"0" if lines[1][-2:-1] == b"1" else b"1") + b"\n"
                table.write_bytes(b"".join(lines))
            elif task == "reuse":
                shutil.copyfile(primary, aux)
            else:
                if task == "flag":
                    data["rows"][0][1] ^= 1
                elif task == "path":
                    data["frontier"][0] = "0" * 64
                elif task == "duplicate":
                    data["open"].append(data["open"][-1])
                elif task == "price":
                    data["weights"][0][0] = -1
                elif task == "lost_row":
                    data["rows"].pop()
                elif task == "supplement":
                    data["rows"][0][2] = "0" * 32
                path.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True))
            check(app, dest, key, task in ("supplement", "reuse"), False)
            print("REJECTED by both", task, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--app", required=True, type=Path)
    args = parser.parse_args()
    challenge(args.app.resolve(), args.folder, args.sha256)
