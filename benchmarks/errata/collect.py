"""Collect pinned data, verifying each raw file before extracting codes. No remote code."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "translations"))
import fetch as f  # noqa: E402

SPEC = json.loads((HERE / "protocol.json").read_bytes())
SUBJECTS = SPEC["subjects"]


def extract(raw, lang, i, subject):
    task = "mmlu_prox_" + lang + "_" + subject
    obj = json.loads(raw) if subject == "results" else None
    if obj is not None:
        f.need(obj["model_name_sanitized"] == f.MODELS[i], "model")
        return {
            s: [
                obj["n-samples"][task[:-7] + s],
                obj["results"][task[:-7] + s]["exact_match,custom-extract"],
            ]
            for s in SUBJECTS
        }
    rows = []
    for line in raw.splitlines():
        entry = json.loads(line)
        doc = entry["doc"]
        k, j = doc["question_id"], doc["question_id_src"]
        f.need(
            type(k) is int and type(j) is int and doc["category"].replace(" ", "_") == subject,
            "identity",
        )
        key = entry["target"]
        f.need(key in list("ABCDEFGHIJ"), "invalid scoring target")
        conflict = (
            []
            if key == doc["answer"] and ord(key) - 65 == doc["answer_index"]
            else [[doc["answer"], doc["answer_index"]]]
        )
        if conflict:
            print("CONFLICT", lang, i, subject, k, j, key, conflict, flush=True)
        f.need(
            entry["filter"] == "custom-extract"
            and entry["metrics"] == ["exact_match"]
            and len(entry["filtered_resps"]) == 1,
            "filter",
        )
        answer = entry["filtered_resps"][0]
        f.need(
            answer in [*list("ABCDEFGHIJ"), "[invalid]"]
            and entry["exact_match"] == int(answer == key),
            "grading",
        )
        options = [doc["option_" + str(t)] for t in range(10)]
        allowed = "".join(
            chr(65 + t) for t, v in enumerate(options) if isinstance(v, str) and v.strip()
        )
        f.need(len(allowed) >= 2, "unusable item")
        if key not in allowed:
            print("MISSING", lang, i, subject, k, j, key, allowed, flush=True)
        digest = f.sha(f.encode([doc["question"], *options]))
        rows.append(
            [
                k,
                j,
                doc["src"],
                key,
                allowed,
                digest,
                "-" if answer == "[invalid]" else answer,
                *conflict,
            ]
        )
    f.need(rows and len({x[0] for x in rows}) == len(rows), "duplicate item")
    return sorted(rows)


def collect(folder, cache, record):
    folder.mkdir(exist_ok=True, parents=True)
    f.need(
        (SPEC["archive"], SPEC["revision"], SPEC["languages"], SPEC["models"])
        == (f.REPO, f.REV, f.LANGS, f.MODELS),
        "archive",
    )
    for name, oid in SPEC["blobs"].items():
        path = folder / Path(name).name
        data = (
            path.read_bytes()
            if path.exists()
            else f.download(
                "https://raw.githubusercontent.com/"
                + SPEC["audit"]
                + "/"
                + SPEC["audit_revision"]
                + "/"
                + name,
                64000,
            )
        )
        f.need(
            sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == oid, "audit hash"
        )
        if not path.exists():
            path.write_bytes(data)
    objects = {}
    existing = (
        json.loads((HERE / "files.json").read_bytes())["objects"]
        if (HERE / "files.json").exists()
        else {}
    )

    def process(job):
        name, meta = job
        lang, number, subject = name.split("-", 2)
        src = cache / (name + ".json.gz")
        dst = folder / (name + ".gz")
        if dst.exists() and not record and name in existing:
            f.need(all(existing[name][k] == v for k, v in meta.items()), "catalog mismatch")
            f.need(f.sha(f.read(dst, 5000000)) == existing[name]["compact"], "cache mismatch")
            return name, existing[name]
        receipt = folder / (name + ".receipt")
        if record and receipt.exists() and dst.exists():
            saved = json.loads(receipt.read_bytes())
            f.need(
                all(saved[k] == v for k, v in meta.items())
                and f.sha(f.read(dst, 5000000)) == saved["compact"],
                "stale partial collection",
            )
            return name, saved
        raw = (
            f.read(src, meta["size"])
            if src.exists()
            else f.download(
                f"{f.HUB}/datasets/{f.REPO}/resolve/{f.REV}/" + meta["path"], meta["size"]
            )
        )
        digest = f.verify(raw, meta)
        result = f.encode(extract(raw, lang, int(number), subject))
        if not dst.exists():
            with dst.open("xb") as out:
                out.write(gzip.compress(result, compresslevel=3, mtime=0))
        f.need(f.read(dst, 5000000) == result, "cache drift")
        saved = dict(**meta, sha256=digest, compact=f.sha(result))
        if record:
            receipt.write_bytes(f.encode(saved))
        return name, saved

    with ThreadPoolExecutor(max_workers=4) as pool:
        catalog = {
            k: v
            for d in pool.map(lambda pair: f.list_files(pair, cache, SUBJECTS), f.KEYS)
            for k, v in d.items()
        }
        f.need(
            len(catalog) == 360 and sum(v["size"] for v in catalog.values()) < 2600000000,
            "archive size",
        )
        print(len(catalog), sum(v["size"] for v in catalog.values()), flush=True)
        for j, (k, v) in enumerate(pool.map(process, catalog.items()), 1):
            objects[k] = v
            if j % 10 == 0:
                print("verified", j, flush=True)
    raw = f.encode(dict(protocol=f.sha((HERE / "protocol.json").read_bytes()), objects=objects))
    dest = HERE / "files.json"
    if record:
        with dest.open("xb") as out:
            out.write(raw)
    f.need(dest.read_bytes() == raw, "source drift")
    print("MATCH", f.sha(raw))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    collect(args.folder, args.cache or args.folder, args.record)
