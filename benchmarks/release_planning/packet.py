"""Export only scheduled ranking proofs. Check public inputs and both release depths."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory

from reprocheck.public_review import encode, require
from reprocheck.release_planner import build_channel, report

NAMES = ("MNLI_dev", "MNLI_test", "SNLI_dev", "SNLI_test")
PARAMETERS = {"max_extra_milli": 1000, "max_forced": 0}


def digest(data):
    return sha256(data).hexdigest()


def file_bytes(p, limit=512000):
    require(not p.is_symlink() and p.is_file() and p.stat().st_size <= limit, "invalid file")
    return p.read_bytes()


def schedules(tables):
    plans = {}
    for name in NAMES:
        calc = report(build_channel(tables[name]), 1000, 0)
        m = calc["models"]
        # With one candidate left, all remaining pair relations are known.
        plans[name] = [m if k == m - 1 else k for k in calc["recommended"]]
    return plans


def roster(folder, pin):
    require(folder.is_dir() and not folder.is_symlink(), "expected packet directory")
    contract = file_bytes(folder / "contract.json")
    require(digest(contract) == pin, "untrusted schedule inputs")
    cfg = json.loads(contract)
    blob = file_bytes(folder / "tables.json")
    tables = json.loads(blob)
    require(set(tables) == set(NAMES), "panel roster")
    trusted = {"pins": cfg["pins"], "parameters": PARAMETERS, "inputs": digest(blob)}
    require(contract == encode(trusted) and set(cfg["pins"]) == set(NAMES), "contract")
    for pair in cfg["pins"].values():
        require(
            set(pair) == {"A", "B"}
            and all(
                type(h) is str and len(h) == 64 and all(c in "0123456789abcdef" for c in h)
                for h in pair.values()
            ),
            "bad pin",
        )
    return cfg, tables


def export(source, dest):
    raw = (Path(__file__).parent / "tables.json").read_bytes()
    tables = json.loads(raw)
    depths = schedules(tables)
    pins = {name: json.loads((source / name / "pins.json").read_bytes()) for name in NAMES}
    contract = encode(dict(parameters=PARAMETERS, inputs=digest(raw), pins=pins))
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "contract.json").write_bytes(contract)
    (dest / "tables.json").write_bytes(raw)
    for name, ks in depths.items():
        for side, k in zip("AB", ks, strict=True):
            if k:
                for suffix in (".anchor", f"-{k}.proof"):
                    leaf = side + suffix
                    (dest / (name + "-" + leaf)).write_bytes(file_bytes(source / name / leaf))
    return digest(contract)


def verify(app, folder, pin):
    config, tables = roster(folder, pin)
    depths = schedules(tables)
    expected = {"contract.json", "tables.json"}
    tasks = {}
    for name, ks in depths.items():
        tasks[name] = []
        for j, k in enumerate(ks):
            if not k:
                continue
            side = "AB"[j]
            prefix = name + "-" + side
            anchor = prefix + ".anchor"
            report_name = prefix + f"-{k}.proof"
            expected.update([anchor, report_name])
            tasks[name].append((j, k, anchor, report_name, config["pins"][name][side]))
    require({x.name for x in folder.iterdir()} == expected, "missing or extra disclosure")

    def accept(packet):
        # Always pass freshly recreated panel bytes. Untrusted filenames or
        # contents never choose the executable, cutoffs or expected anchor.
        with TemporaryDirectory() as temp:
            args = []
            for name, rows in tasks.items():
                for j, k, anchor, proof, expected_pin in rows:
                    table = tables[name]
                    panel = encode(dict(table, fixed=table["fixed"][j]))
                    a = file_bytes(packet / anchor, 96_000)
                    require(digest(a) == expected_pin, "wrong enrollment")
                    f = file_bytes(packet / proof, 16_384)
                    files = []
                    for suffix, blob in (("panel", panel), ("anchor", a), ("report", f)):
                        path = Path(temp) / f"{name}-{j}.{suffix}"
                        path.write_bytes(blob)
                        files.append(path)
                    args.extend([files[0], files[1], expected_pin, k, files[2]])
                if args:
                    process = run(
                        [str(app), "verify-pair" if len(args) == 10 else "verify", *map(str, args)],
                        capture_output=True,
                    )
                    require(process.returncode == 0, "ranking proof rejected")
                    args.clear()

    accept(folder)
    return depths, expected, accept


def negatives(app, folder, pin, source, accept):
    # Keyed to the archived 0.46 case. A valid winner-only certificate
    # must still be rejected in place of an authorized full order.
    def rejected(f, error):
        try:
            f()
        except ValueError as exc:
            require(str(exc) == error, "unexpected rejection")
        else:
            raise ValueError("accepted changed packet")

    with TemporaryDirectory() as td:
        bad = Path(td) / "changed"
        copytree(folder, bad)
        rejected(lambda: roster(bad, "f" * 64), "untrusted schedule inputs")
        a = bad / "SNLI_test-A-5.proof"
        alternate = source / "SNLI_test/A-1.proof"
        panel = source / "SNLI_test/A.json"
        anchor = bad / "SNLI_test-A.anchor"
        check = run(
            [
                str(app),
                "verify",
                str(panel),
                str(anchor),
                digest(file_bytes(anchor)),
                "1",
                str(alternate),
            ],
            capture_output=True,
        )
        require(check.returncode == 0, "alternate control must verify alone")
        a.write_bytes(file_bytes(alternate))
        rejected(lambda: accept(bad), "ranking proof rejected")
        a.write_bytes(file_bytes(folder / a.name))
        (bad / "SNLI_test-B-5.proof").write_bytes(file_bytes(source / "SNLI_test/B-5.proof"))
        rejected(lambda: verify(app, bad, pin), "missing or extra disclosure")
        (bad / "tables.json").write_bytes(file_bytes(folder / "tables.json") + b" ")
        rejected(lambda: roster(bad, pin), "contract")
    print("PASS four controls including an individually valid but wrong cutoff")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--folder", type=Path, required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pin")
    g.add_argument("--from-proofs", type=Path)
    ap.add_argument("--controls", type=Path)
    opt = ap.parse_args()
    pin = export(opt.from_proofs, opt.folder) if opt.from_proofs else opt.pin
    print("PIN", pin, flush=True)
    result, files, checker = verify(opt.app.resolve(), opt.folder, pin)
    print("PASS", len(files), "files", result, flush=True)
    if opt.controls:
        negatives(opt.app.resolve(), opt.folder, pin, opt.controls, checker)
