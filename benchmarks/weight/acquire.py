"""Reduce two-view Arena-Hard v2.0 files without persisting prompts."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote
import argparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "swap"))
from fetch import CODE, split  # noqa: E402

CAT = json.loads((HERE / "catalog.json").read_bytes())
ROOT = f"https://huggingface.co/datasets/lmarena-ai/arena-hard-auto/resolve/{CAT['version']}/data/arena-hard-v2.0/model_judgment/"


def compress(path, raw):
    rows = []
    h = sha256()
    size = 0
    for line in raw:
        h.update(line)
        size += len(line)
        item = json.loads(line)
        games = item["games"]
        if len(games) != 2:
            raise ValueError("expected two games")
        prompts = []
        missing = []
        grades = []
        for i, game in enumerate(games):
            g = game or {}
            label = g.get("score")
            missing.append(int(label not in CODE))
            c = CODE.get(label, 2)
            grades.append(str(c if i else 4 - c))
            p = g.get("prompt") or []
            text = (
                p[-1].get("content", "")
                if isinstance(p, list) and p and isinstance(p[-1], dict)
                else p
            )
            prompts.append(split(text) if isinstance(text, str) else None)
        a, b = prompts
        status = "unparsed" if not a or not b else ("ok" if a == (b[0], b[2], b[1]) else "mismatch")
        key = sha256(a[0].encode()).hexdigest() if a else ""
        rows.append(
            [
                item["uid"],
                item["category"],
                item["baseline"],
                item["judge"],
                item["model"],
                "".join(grades),
                missing,
                status,
                key,
            ]
        )
    return dict(path=path, size=size, source=h.hexdigest(), rows=rows)


def acquire(arg):
    folder, i = arg
    path = CAT["files"][i]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+\.jsonl", path):
        raise ValueError("filename")
    dest = folder / f"{i}.json"
    try:
        if dest.is_file():
            data = json.loads(dest.read_bytes())
            if data["path"] != path:
                raise ValueError("cache key")
        else:
            pin = CAT["pins"][path]
            cmd = [
                "curl",
                "-fsSL",
                "--proto",
                "=https",
                "--max-filesize",
                str(pin["size"]),
                "--max-time",
                "750",
                ROOT + quote(path) + "?download=true",
            ]
            with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
                data = compress(path, proc.stdout)
                if proc.wait() != 0:
                    raise ValueError("download failed")
            if any(data[k] != v for k, v in pin.items()):
                raise ValueError("unexpected raw digest")
            tmp = dest.with_suffix(".partial")
            tmp.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")))
            tmp.replace(dest)
        if any(data[k] != v for k, v in CAT["pins"][path].items()):
            raise ValueError("wrong cached original")
        print("OK", i, path, len(data["rows"]), data["size"], flush=True)
        return True
    except (ValueError, OSError, TypeError, KeyError, subprocess.CalledProcessError) as e:
        print("ERROR", i, path, type(e).__name__, str(e)[:100], flush=True)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(acquire, [(args.folder, i) for i in range(len(CAT["files"]))]))
    print(sum(done), "of", len(done))
    if not all(done):
        raise SystemExit(1)
