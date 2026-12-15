"""Recompute every scope and every robustness control without network access."""

import argparse
from collections import Counter
from itertools import combinations
from assemble import HERE, read, save, f
from reprocheck.errata import summarize_errata, sign
from reprocheck.translations import normalize_items, profiles, witness
import sys

sys.path.insert(0, str(f.HERE))
from verify import changed as patch_panel  # noqa: E402


def slot_audit(panel):
    masks = {k: letters for rows in panel["subjects"].values() for k, _, _, letters in rows}
    earlier = read(f.HERE / "results.json")
    formats = read(f.HERE / "formats.json")
    diff = []
    total = Counter()

    def check(name, obj, record):
        obj = dict(obj, items=[[*item, masks[item[0]]] for item in obj["items"]])
        rows, slots = normalize_items(obj)
        for pair, r in record["pairs"].items():
            a, b = r["direction"]
            exact, loose = profiles(rows, a, b, slots)
            total["curves"] += 1
            if exact.local != r["curve"] or loose.local != r["flat"]:
                diff.append([name, pair, "curve", exact.local, loose.local])
                total["changed_curve"] += 1
            for scenario in r["settings"]:
                total["examples"] += 1
                ex = scenario["example"]
                feasible = all(key in slots[k] for k, key in ex["shared"]) and all(
                    key in slots[k] for k, _, key in ex["local"]
                )
                q = exact.radius(scenario["d"])
                f.need(q is not None, "no feasible correction")
                alt = loose.radius(scenario["d"])
                altered = q != scenario["q"] or alt != scenario["loose"]
                if altered or not feasible:
                    replacement = witness(rows, obj["languages"], a, b, exact, q, slots)
                    f.need(
                        replacement["margin_after"] <= 0
                        and all(y in slots[k] for k, y in replacement["shared"])
                        and all(y in slots[k] for k, _, y in replacement["local"]),
                        "bad masked replay",
                    )
                    diff.append([name, pair, scenario["d"], q, alt, feasible, replacement])
                    total["changed_radius"] += altered
                    total["impossible"] += not feasible

    for group, prefix in [("primary", ""), ("transfer", "transfer_")]:
        panels = read(f.HERE / (prefix + "panels.json"))
        names = list(panels)
        panels[group] = dict(
            models=f.MODELS, languages=f.LANGS, items=[r for s in names for r in panels[s]["items"]]
        )
        for name, obj in panels.items():
            if group == "primary":
                for omit in ["none", *f.LANGS]:
                    key = ("all" if name == group else name) + "/" + omit
                    js = [j for j, lng in enumerate(f.LANGS) if lng != omit]
                    selected = dict(
                        obj,
                        items=[[i, y, [cols[j] for j in js]] for i, y, cols in obj["items"]],
                        languages=[f.LANGS[j] for j in js],
                    )
                    check(key, selected, earlier[key])
            changes = formats[group]["edits"]
            for policy, rec in formats[group]["decisions"][name].items():
                patches = (
                    changes[name][policy]
                    if name != group
                    else [r for s in names for r in changes[s][policy]]
                )
                check(name + "/" + policy, patch_panel(obj, patches), rec)
    print("slot audit", dict(total), flush=True)
    return dict(summary=total, diff=diff)


def policies(panel, alignment, hist):
    actions = panel["edits"]
    return dict(
        primary=actions,
        replace=[[i, y] for i, y in actions if y != "~"],
        drop=[[i, "~"] for i, _ in actions],
        broad=[
            [r["id"], "~"] for r in alignment["audit"] if r["status"] not in {"resolved", "absent"}
        ],
        old_duplicate=[["6192", "G"]],
        index=[["3787", "B"]],
        latest=[[r["id"], r["new"]] for r in hist["changes"] if r["status"] == "old"],
        earlier=[[r["id"], r["old"]] for r in hist["changes"] if r["status"] == "new"],
    )


def brief(audit):
    transitions = []
    for scope in audit["scopes"]:
        for a, b in combinations(range(len(scope["before"])), 2):
            before, after = [sign(v[a] - v[b]) for v in (scope["before"], scope["after"])]
            if before != after:
                transitions.append([scope["subject"], scope["language"], a, b, before, after])
    return dict(
        minimum=audit["minimum"],
        nonzero=len(audit["nonzero"]),
        alone=len(audit["alone"]),
        mutable=sum(len(r["sensitive"]) for r in audit["scopes"]),
        strict=sum(x * y < 0 for *_, x, y in transitions),
        transitions=transitions,
    )


def run(record):
    panel = read(HERE / "panel.json")
    alignment = read(HERE / "alignment.json")
    actions = policies(panel, alignment, read(HERE / "history.json"))
    results = {}
    for policy, edits in actions.items():
        audit = summarize_errata(dict(panel, edits=edits))
        if policy == "primary":
            save("report", audit, record)
        item = brief(audit)
        results[policy] = dict(edits=edits, **item)
        print(
            policy,
            len(edits),
            "actions",
            item["nonzero"],
            "affect gaps",
            item["alone"],
            "alone",
            item["minimum"],
            "required",
            item["mutable"],
            "mutable",
            item["strict"],
            "flips",
            len(item["transitions"]),
            "changes",
            flush=True,
        )
    print("primary target", results["primary"]["minimum"] * 2 <= len(actions["primary"]))
    save("controls", results, record)
    save("slots", slot_audit(panel), record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    run(parser.parse_args().record)
