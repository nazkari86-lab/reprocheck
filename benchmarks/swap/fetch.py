"""Reduce public judge files in memory. Cache only labels, UID keys and integrity metadata."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
CAT = json.loads((HERE / "catalog.json").read_bytes())
BASE = f"https://huggingface.co/datasets/lmarena-ai/arena-hard-auto/resolve/{CAT['version']}/data/arena-hard-v0.1/model_judgment/"
CODE = {
    "A>>B": 4,
    "B<<A": 4,
    "A>B": 3,
    "B<A": 3,
    "A=B": 2,
    "B=A": 2,
    "B>A": 1,
    "A<B": 1,
    "B>>A": 0,
    "A<<B": 0,
}


def split(s):
    a, sep, b = s.partition("<|The Start of Assistant A's Answer|>")
    c, mid, d = b.partition("<|The End of Assistant A's Answer|>")
    _, start, e = d.partition("<|The Start of Assistant B's Answer|>")
    f, end, _ = e.partition("<|The End of Assistant B's Answer|>")
    return (a, c, f) if all((sep, mid, start, end)) else None


def reduce_file(path, raw):
    judge, model = path[:-6].split("/")
    rows = {}
    flags = {}

    def mark(code):
        flags[code] = 1 + flags.get(code, 0)

    for line in raw.splitlines():
        x = json.loads(line)
        uid = str(x["uid"])
        if uid in rows:
            raise ValueError("duplicate UID")
        if x.get("judge") != judge:
            mark("judge_alias")
        if x.get("model") != model:
            mark("model_alias")
        if x.get("baseline") != "gpt-4-0314":
            mark("baseline")
        if x.get("category") != "arena-hard-v0.1":
            mark("category")
        g = x["games"]
        if len(g) != 2:
            raise ValueError("games")
        a, b = [split((v or {}).get("user_prompt") or "") for v in g]
        if not a or not b:
            mark("no_parse")
        elif a != (b[0], b[2], b[1]):
            mark("different_text")
        labels = []
        for i, v in enumerate(g):
            s = (v or {}).get("score")
            if s not in CODE:
                mark("missing" + str(i))
            k = CODE.get(s, 2)
            labels.append(str(k if i else 4 - k))
        rows[uid] = "".join(labels)
    return dict(
        path=path, sha256=hashlib.sha256(raw).hexdigest(), size=len(raw), flags=flags, rows=rows
    )


def download(params):
    folder, path = params
    try:
        if not re.fullmatch(r"[\w.\-]+/[\w.\-]+\.jsonl", path):
            raise ValueError("name")
        output = folder / (str(CAT["files"].index(path)) + ".json")
        if output.exists():
            item = json.loads(output.read_bytes())
            if item["path"] != path:
                raise ValueError("wrong cache")
        else:
            raw = subprocess.check_output(
                [
                    "curl",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--retry",
                    "2",
                    "--retry-max-time",
                    "70",
                    "--max-time",
                    "100",
                    "--max-filesize",
                    "35000000",
                    BASE + quote(path) + "?download=true",
                ]
            )
            item = reduce_file(path, raw)
            temp = output.with_suffix(".partial")
            temp.write_text(json.dumps(item, sort_keys=True, separators=(",", ":")))
            temp.replace(output)
        print(path, len(item["rows"]), item["flags"], flush=True)
        return True
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        print("ERROR", path, str(e)[:90], flush=True)
        return False


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    args.folder.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        ok = list(pool.map(download, [(args.folder, path) for path in CAT["files"]]))
    print(sum(ok), "of", len(ok))
    if not all(ok):
        raise SystemExit(1)
