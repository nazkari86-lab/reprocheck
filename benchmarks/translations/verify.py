"""Self-contained verifier for the frozen panels. No imports from ReproCheck."""

import hashlib
from itertools import combinations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    "alignment": "6235ede037c3bb2a6b9679a1de28aaa945c45ce9eed63e30158fddf0d4cf1c1f",
    "files": "49d408e39258b176b30d726f9037ee2bbb174b045ecfa1ae640d8bb6b9c76edd",
    "format_protocol": "eebd6ce0e68da192f47fe5de9e552db5d20637cd328c507bcf319462ebcbb0ee",
    "formats": "d6447d8eb0fc1abf14203c19b83e4e0ba725b626dde83017699f73cb04db8aa1",
    "panels": "d16d9423c6182db147c1e92061104ee4495d053d68628ac3f8b9cd4dcd9a77df",
    "protocol": "c2a1f379f6436d14b3cab5a3e26194a2395e4b385c505579cca21ccb68911530",
    "results": "71100b79621f7f53ff9c928131a8e230a31f5bc4cb1d3dffb98da70502738d25",
    "transfer_alignment": "39ac614fbafb346b5739f8cd0aa2b6ba26dddd7ab93b03f77b2d5793da28c4e0",
    "transfer_files": "bcedd93483894748fb7e0b8b01a98facfbf6cd2f526e31c09ff5bb6a449dcac9",
    "transfer_panels": "fd8c1190448ab8d17d2ae24d38a605e72986b2f7b09845a0e1cb733964e8b027",
}
ABC = "ABCDEFGHIJ"


def need(x, why):
    if not x:
        raise ValueError(why)


def digest(obj):
    return hashlib.sha256(
        (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()


def read(k):
    raw = (ROOT / (k + ".json")).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == PINS[k], "changed " + k)
    return json.loads(raw)


def direction(a, b):
    return (a > b) - (a < b)


def recount(rows):
    return [sum(y == r[k] for _, y, cols in rows for r in cols) for k in range(4)]


def check_proof(rows, langs, w, v, proof, q, d):
    changes = proof["shared"]
    edits = proof["local"]
    keys = dict(changes)
    overrides = {(idx, lang): target for idx, lang, target in edits}
    need(len(keys) == len(changes) == q and len(edits) == len(overrides) == d, "budget")
    score = 0
    for idx, letter, cols in rows:
        key = keys.pop(idx, letter)
        need(key in list(ABC) and (key != letter or [idx, key] not in changes), "shared key")
        for lang, s in zip(langs, cols, strict=True):
            if (idx, lang) in overrides:
                target = overrides.pop((idx, lang))
                need(target in list(ABC) and target != key, "override")
            else:
                target = key
            score += int(s[w] == target) - int(s[v] == target)
    need(not keys and not overrides and score == proof["margin_after"] <= 0, "replayed margin")


def curves(rows, w, v):
    # Prove a lower bound using independent maxima for the two savings.
    # Prove attainability by constructing a single order and tracking counts
    # of available gain-two and gain-one overrides in its remaining cells.
    totals = [0, 0, 0]
    blocks = [[], []]
    for idx, letter, cols in rows:
        scores = [0] * 10
        twos = [0] * 10
        min_score = 0
        for s in cols:
            if s[w] == s[v]:
                continue
            if s[w] != "-":
                scores[ABC.index(s[w])] += 1
            if s[v] != "-":
                min_score -= 1
                scores[ABC.index(s[v])] -= 1
                if s[w] != "-":
                    twos[ABC.index(s[w])] += 1
        j = ABC.index(letter)
        m, t = scores[j], twos[j]
        totals[0] += m
        totals[1] += t
        totals[2] += m - min_score - 2 * t

        def value(key_score, key_twos):
            a = m - key_score
            z = a + key_twos - t
            return (a, z, key_twos - t, -a - 2 * (key_twos - t))

        options = [value(scores[i], twos[i]) for i in range(10)]
        blocks[0].append(options)
        blocks[1].append([value(m, t), value(min_score, 0)])
    answers = []
    optimistic = []
    for group in blocks:
        orders = []
        for dim in (0, 1):

            def ranking(x):
                return (x[dim], x[1 - dim])

            orders.append(
                sorted((max(opts, key=ranking) for opts in group), key=ranking, reverse=True)
            )
        values = []
        current = [totals.copy(), totals.copy()]
        for q in range(len(rows) + 1):
            if q:
                for mode in [0, 1]:
                    gain, _, dt, ds = orders[mode][q - 1]
                    current[mode][0] -= gain
                    current[mode][1] += dt
                    current[mode][2] += ds
            lower = max(0, (current[0][0] + 1) // 2, current[1][0] - current[1][1])
            if not answers:
                optimistic.append(max(0, (current[0][0] + 1) // 2))

            def attack(m, t, s):
                used = min(t, (max(0, m) + 1) // 2)
                left = max(m - 2 * used, 0)
                need(0 <= left <= s and t >= 0, "insufficient available cells")
                return used + left

            upper = min(attack(*state) for state in current)
            need(upper == lower, "unresolved gap in independent certificate")
            values.append(lower)
            if not lower:
                break
        answers.append(values)
    return *answers, optimistic


def verify(panel, record, full=True):
    global checked, proofs
    rows = panel["items"]
    langs = panel["languages"]
    hits = recount(rows)
    invalid = [sum(s[i] == "-" for _, _, cols in rows for s in cols) for i in range(4)]
    n = len(rows)
    cells = n * len(langs)
    top = [i for i, x in enumerate(hits) if x == max(hits)]
    need(
        record["hits"] == hits
        and record["invalid"] == invalid
        and record["top"] == top
        and record["panel"] == digest(panel)
        and record["n"] == n
        and record["b"] == n // 100
        and record["d"] == cells // 100,
        "panel score",
    )
    nearest = n + 1
    for i, j in combinations(range(4), 2):
        pair = record["pairs"][str(i) + str(j)]
        w, v = (i, j) if hits[i] >= hits[j] else (j, i)
        margin = hits[w] - hits[v]
        need(pair["direction"] == [w, v] and pair["margin"] == margin, "pair")
        common, loose, optimistic = curves(rows, w, v)
        need(common == pair["curve"] and loose == pair["flat"], "costs")
        for pct, s in zip([0, 1, 2] if full else [1], pair["settings"], strict=True):
            d = cells * pct // 100
            q = next(k for k, vv in enumerate(common) if vv <= d)
            loose_q = next(k for k, vv in enumerate(loose) if vv <= d)
            need(
                s["shortcut"] == next(k for k, vv in enumerate(optimistic) if vv <= d),
                "optimistic bound",
            )
            count = max(0, (margin - 2 * d + 2 * len(langs) - 1) // (2 * len(langs)))
            need(
                (s["d"], s["q"], s["loose"], s["count"], s["survives"])
                == (d, q, loose_q, count, q > n // 100),
                "budget decision",
            )
            check_proof(rows, langs, w, v, s["example"], q, common[q])
            if pct == 1 and w in top:
                nearest = min(nearest, q)
            proofs += 1
        checked += 1
    need(nearest == record["radius"], "overall radius")


def changed(panel, patches):
    edits = {(idx, j, i): v for idx, j, i, v in patches}
    need(len(patches) == len(edits), "conflicting edits")
    rows = []
    for idx, y, cols in panel["items"]:
        out = []
        for j, col in enumerate(cols):
            line = ""
            for i, x in enumerate(col):
                v = edits.pop((idx, j, i), x)
                need(v in list(ABC + "-"), "invalid code")
                line += v
            out.append(line)
        rows.append([idx, y, out])
    need(not edits, "unmatched patch")
    return dict(panel, items=rows)


checked = proofs = 0


def main():
    design = read("protocol")
    secondary = read("format_protocol")
    raw = read("results")
    variants = read("formats")
    langs = design["languages"]
    all_files = {}
    n = total = invalid = metrics = 0
    for prefix, group, subjects in [
        ("", "primary", design["subjects"]),
        ("transfer_", "transfer", secondary["new_subjects"]),
    ]:
        manifest = read(prefix + "files")
        need(manifest["protocol"] == PINS["format_protocol" if prefix else "protocol"], "design")
        for key, info in manifest["objects"].items():
            need(all_files.get(key, info) == info, "changed summary")
            all_files[key] = info
        panels = read(prefix + "panels")
        refs = read(prefix + "alignment")
        for subject in subjects:
            p = panels[subject]
            need(p["languages"] == langs and p["models"] == design["models"], "models")
            for j, lang in enumerate(langs):
                for i in range(4):
                    ref = refs[f"{lang}-{i}-{subject}"]
                    need(len(p["items"]) == ref["n"], "n")
                    scores = [rows[j][i] for _, _, rows in p["items"]]
                    hits = sum(r == y for r, (_, y, _) in zip(scores, p["items"], strict=True))
                    need(
                        hits == ref["hits"]
                        and scores.count("-") == ref["invalid"]
                        and abs(hits / len(scores) - ref["accuracy"]) < 1e-12,
                        "published score",
                    )
                    metrics += 1
                    total += len(scores)
                    invalid += scores.count("-")
            n += len(p["items"])
        merged = [r for subj in subjects for r in panels[subj]["items"]]
        need(len({r[0] for r in merged}) == len(merged), "duplicate sources")
        panels[group] = dict(models=design["models"], languages=langs, items=merged)
        if group == "primary":
            main_rows = []
            for name, p in panels.items():
                for omit in ["none", *langs]:
                    js = [i for i, code in enumerate(langs) if code != omit]
                    a = dict(
                        p,
                        languages=[langs[i] for i in js],
                        items=[[idx, y, [c[i] for i in js]] for idx, y, c in p["items"]],
                    )
                    rec = raw[("all" if name == group else name) + "/" + omit]
                    verify(a, rec, omit == "none")
                    if omit == "none" and name != group:
                        main_rows.extend(
                            (pair["settings"][1], rec["b"]) for pair in rec["pairs"].values()
                        )
            gain = sum(s["q"] > s["loose"] for s, _ in main_rows)
            decision = sum(s["q"] > b >= s["loose"] for s, b in main_rows)
            need(len(main_rows) == 24 and gain == 14 and decision == 1, "primary")
            print(
                "Primary",
                gain,
                "of",
                len(main_rows),
                "strictly larger radii,",
                decision,
                "changed decision, target",
                gain >= 6,
            )
        changes = variants[group]["edits"]
        transitions = flips = recovered = extra_hits = 0
        for name, p in panels.items():
            old = recount(p["items"])
            for policy in ("published", "space", "boundary", "flex"):
                patches = (
                    changes[name][policy]
                    if name != group
                    else [r for subj in subjects for r in changes[subj][policy]]
                )
                record = variants[group]["decisions"][name][policy]
                obj = changed(p, patches)
                verify(obj, record)
                fresh = recount(obj["items"])
                diff = []
                for i, j in combinations(range(4), 2):
                    before = direction(old[i], old[j])
                    after = direction(fresh[i], fresh[j])
                    if before != after:
                        diff.append([i, j, "tie" if before * after == 0 else "flip"])
                need(diff == record["changes"], "policy effects")
                if name != group and policy == "flex":
                    transitions += sum(row[-1] == "tie" for row in diff)
                    flips += sum(row[-1] == "flip" for row in diff)
                    extra_hits += sum(fresh) - sum(old)
                    recovered += len(patches)
        print(
            group,
            "extra codes",
            recovered,
            "extra hits",
            extra_hits,
            "strict flips",
            flips,
            "tie changes",
            transitions,
        )
        if prefix:
            print("Transfer target", flips + transitions >= 1)
    need((n, total, invalid, metrics, len(all_files)) == (4264, 102336, 7074, 144, 168), "coverage")
    print(
        "PASS",
        n,
        "sources,",
        total,
        "predictions,",
        invalid,
        "invalid,",
        metrics,
        "published scores,",
        len(all_files),
        "pinned files",
    )
    print("PASS", checked, "pairs with both full frontiers,", proofs, "minimal witnesses")


if __name__ == "__main__":
    main()
