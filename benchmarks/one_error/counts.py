"""Regenerate counts without retaining raw votes, sentences or row identifiers."""

import argparse
from hashlib import sha256
from pathlib import Path

from freeze import PREV, ROOT, data, save
from transfer import PLAN, ORDER, UP, records, data as reload_data
from reprocheck.public_review import require


def counts(folder):
    pins = data(ROOT, "protocol")["pins"]
    need = data(ROOT, "stress")["sha256"]
    require(sha256((UP / "protocol.json").read_bytes()).hexdigest() == need, "wrong files")
    batches, flags = reload_data(folder, True)
    require(batches == data(PREV, "batches", pins["batches"]), "cases")
    require(flags == data(PREV, "observed", pins["observed"])["flags"], "flags")
    raw = {Path(f).name: records(folder, f) for f in PLAN["sources"]}
    out = {}
    for tag, rows in flags.items():
        votes = raw["chaosNLI_" + ("snli" if tag.startswith("SNLI") else "mnli_m") + ".jsonl"]
        ids = set(raw[tag + "_roberta-base_0.json"]) & set(votes)
        order = sorted(ids, key=lambda k: (sha256(f"rc56/{tag}/{k}".encode()).hexdigest(), k))
        old = [votes[k]["label_count"][ORDER.index(votes[k]["old_label"])] for k in order]
        out[tag] = [old[i : i + 9] for i in range(0, len(old), 9)]
        require([[int(x <= 50) for x in a] for a in out[tag]] == rows, "wrong old label")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    save("counts", counts(args.folder), args.record)
