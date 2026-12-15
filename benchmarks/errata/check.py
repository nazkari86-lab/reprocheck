"""Independent replay with signed subset enumeration by margin, standard library only."""

from pathlib import Path
from hashlib import sha256
from itertools import combinations, product
from collections import Counter
import json

ROOT = Path(__file__).resolve().parent
PINS = {
    "panel": "424734d7baa528dcedc8995e935c1370237bf786ae4aed48122960da7d615753",
    "alignment": "af94f5b34f9989d8244e33c952dc6f36c811c7486b38d03d88ae0e783b6be47c",
    "controls": "190e8a35bab8576f69b458afd461e6943b89c7f81024bc29c4fbdb20a6f0d26f",
    "report": "4015d2d97c8d54e4f5edc7f2c33243d97d72344a7032dd7c5ef9d64cf6679ed3",
    "history": "3d1a2702c5b09491c0fb02079d07917e67333db101599088d0171262dcfe1f14",
}


def need(check, why):
    if not check:
        raise ValueError(why)


def get(k):
    raw = (ROOT / (k + ".json")).read_bytes()
    need(sha256(raw).hexdigest() == PINS[k], "wrong evidence " + k)
    return json.loads(raw)


def sign(n):
    return (n > 0) - (n < 0)


def direct(start, deltas):
    # Keep the signed shifts. Count each subset by adding the two branches.
    counts = Counter({start: 1})
    for d in deltas:
        counts.update({g + d: c for g, c in list(counts.items())})
    return counts


def verify():
    panel = get("panel")
    report = get("report")
    alignment = get("alignment")
    controls = get("controls")
    hist = get("history")
    idx = {
        i: (s, key, answers, slots)
        for s, rows in panel["subjects"].items()
        for i, key, answers, slots in rows
    }
    need(
        report["panel_sha256"] == PINS["panel"]
        and len(idx) == sum(map(len, panel["subjects"].values())),
        "panel",
    )
    languages = panel["languages"]
    names = panel["models"]
    scores = alignment["scores"]
    need(len(scores) == len(panel["subjects"]) * len(languages) * len(names), "scores")
    for s, rows in panel["subjects"].items():
        for t, lang in enumerate(languages):
            for i in range(len(names)):
                n, h, score = scores[f"{lang}-{i}-{s}"]
                need(
                    n == len(rows)
                    and h == sum(c[t][i] == y for _, y, c, _ in rows)
                    and abs(h / n - score) < 1e-12,
                    "accuracy",
                )
    issues = alignment["audit"]
    acts = {x["id"]: x["action"] for x in issues if x.get("action")}
    need(
        len(issues) == 89 and len(acts) == len(panel["edits"]) and acts == dict(panel["edits"]),
        "action roster",
    )
    need(
        all(v == "~" or (v in idx[k][3] and v != idx[k][1]) for k, v in acts.items()),
        "empty target",
    )
    need(
        hist["probes"] == [["C", 1, 7], ["C", 1, 7], ["C", 2, 6]]
        and alignment["conflicts"] == [[3787, 3983, "C", ["C", 1]]],
        "conflict",
    )
    need(
        {k: v["edits"] for k, v in controls.items()}
        == {
            "primary": list(map(list, acts.items())),
            "replace": [[i, v] for i, v in acts.items() if v != "~"],
            "drop": [[i, "~"] for i in acts],
            "broad": [
                [x["id"], "~"] for x in issues if x["status"] in ("outside", "withdraw", "replace")
            ],
            "old_duplicate": [["6192", "G"]],
            "index": [["3787", "B"]],
            "latest": [[x["id"], x["new"]] for x in hist["changes"] if x["status"] == "old"],
            "earlier": [[x["id"], x["old"]] for x in hist["changes"] if x["status"] == "new"],
        },
        "policy",
    )
    need(
        len(report["scopes"]) == (len(panel["subjects"]) + 1) * (len(languages) + 1), "scope count"
    )
    tables = {}
    for scope in report["scopes"]:
        s, lang = scope["subject"], scope["language"]
        js = [t for t, lng in enumerate(languages) if lang in (lng, "*")]
        rows = {i: (y, [c[t] for t in js]) for i, (sub, y, c, _) in idx.items() if s in (sub, "*")}
        old = [sum(r[j] == y for y, cols in rows.values() for r in cols) for j in range(len(names))]
        need(
            js
            and rows
            and (s, lang) not in tables
            and scope["before"] == old
            and scope["n"] == len(rows) * len(js),
            "scope",
        )
        tables[s, lang] = (scope, rows)
    for policy, control in controls.items():
        flag = policy == "primary"
        changed = []
        used = set()
        single = set()
        effects = set()
        mutable = 0
        for (s, lang), (scope, rows) in tables.items():
            old = scope["before"]
            shifts = {}
            for k, new in control["edits"]:
                if k not in rows:
                    continue
                y, cols = rows[k]
                shifts[k] = [
                    sum((r[j] == new) - (r[j] == y) for r in cols) for j in range(len(names))
                ]
                if len(set(shifts[k])) > 1:
                    effects.add(k)
            new = [a + sum(row[j] for row in shifts.values()) for j, a in enumerate(old)]
            if flag:
                need(new == scope["after"] and scope["decisions"] == len(shifts), "all actions")
            sensitive = []
            for a, b in combinations(range(len(names)), 2):
                gap = old[a] - old[b]
                lhs, rhs = sign(gap), sign(new[a] - new[b])
                if lhs != rhs:
                    changed.append([s, lang, a, b, lhs, rhs])
                ds = {k: v[a] - v[b] for k, v in shifts.items()}
                if abs(gap) > sum(map(abs, ds.values())):
                    continue
                counts = direct(gap, ds.values())
                differences = sum(n for m, n in counts.items() if sign(m) != lhs)
                if not differences:
                    continue
                mutable += 1
                piv = {}
                for k, d in ds.items():
                    if not d:
                        continue
                    others = direct(gap, (v for i, v in ds.items() if i != k))
                    num = sum(n for v, n in others.items() if sign(v) != sign(v + d))
                    if num:
                        piv[k] = str(num)
                        used.add(k)
                        if sign(gap + d) != lhs:
                            single.add(k)
                sensitive.append(
                    dict(
                        pair=[a, b],
                        low=min(counts),
                        high=max(counts),
                        changed=str(differences),
                        pivotal=piv,
                    )
                )
            if flag:
                need(sensitive == scope["sensitive"], "individual counts")
        need(
            control["transitions"] == changed
            and control["strict"] == sum(x * y < 0 for *_, x, y in changed),
            "transitions",
        )
        need(
            (mutable, len(used), len(single), len(effects))
            == tuple(control[k] for k in ["mutable", "minimum", "alone", "nonzero"]),
            "review counts",
        )
        if flag:
            need(
                sorted(used) == sorted(report["required"])
                and len(used) == report["minimum"]
                and sorted(single) == report["alone"]
                and sorted(effects) == report["nonzero"]
                and sorted(acts.keys() - used) == report["omitted"],
                "support",
            )
        print("PASS", policy, "required", len(used), "transitions", len(changed))
    # Independently rescore all choices of the twelve official key changes here.
    current = dict(controls["latest"]["edits"])
    rows = tables["health", "zh"][1]
    choices = [k for k in current if k in rows]
    fixed = [
        sum(cols[0][t] == key for k, (key, cols) in rows.items() if k not in current)
        for t in range(4)
    ]

    def apply(moved):
        return [
            fixed[t]
            + sum(rows[k][1][0][t] == (current[k] if k in moved else rows[k][0]) for k in choices)
            for t in range(4)
        ]

    need(len(choices) == 12 and len(current) == 13 and current["6192"] == "G", "upstream edits")
    need(
        apply(set()) == [196, 200, 201, 169]
        and apply({"6192"}) == [197, 201, 200, 170]
        and apply(set(choices)) == [198, 203, 204, 171],
        "upstream standings",
    )
    winners = Counter()
    for binary in product((False, True), repeat=len(choices)):
        values = apply({k for k, on in zip(choices, binary, strict=True) if on})
        winners[tuple(i for i, n in enumerate(values) if n == max(values))] += 1
    need(winners == {(1,): 640, (2,): 2560, (1, 2): 896}, "winner distribution")
    print("PASS all 4096 health assignments, Llama 2560, Gemma 640, ties 896")
    for k, proof in report["required"].items():
        _, rows = tables[proof["subject"], proof["language"]]
        a, b = proof["pair"]
        ids = set(proof["also"])
        need(
            k not in ids
            and len(ids) == len(proof["also"])
            and ids <= acts.keys()
            and ids <= rows.keys(),
            "context",
        )

        def score(chosen):
            total = 0
            for i, (y, cols) in rows.items():
                key = acts[i] if i in chosen else y
                total += sum((r[a] == key) - (r[b] == key) for r in cols)
            return total

        before = score(ids)
        after = score(ids | {k})
        need(
            (before, after) == (proof["keep"], proof["accept"]) and sign(before) != sign(after),
            "two completions",
        )
    print(
        "PASS",
        len(idx),
        "questions",
        len(idx) * len(languages) * len(names),
        "predictions",
        len(scores),
        "published scores",
        len(tables) * 6,
        "comparisons",
        len(acts),
        "actions",
        len(report["required"]),
        "witnesses",
    )


if __name__ == "__main__":
    verify()
