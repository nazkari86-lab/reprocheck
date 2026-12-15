"""Score only at the first sufficient prefix. Scheduler cannot see the reverse table."""

import json
import argparse
from fractions import Fraction
from pathlib import Path
from hashlib import sha256

from reprocheck.swap import schedule, validate
from prepare import dump, MAIN
from oracle import Profile, direct, minimum


def record(panel, second, policy):
    rows = {m: ["?"] * len(s) for m, s in second.items()}
    calls = []

    def answer(m, i):
        assert rows[m][i] == "?"
        rows[m][i] = second[m][i]
        calls.append((m, i))
        return rows[m][i]

    result = schedule(panel, policy, answer)
    mask = {m: "".join(cs) for m, cs in rows.items()}
    assert result["finished"] and direct(panel, mask) == direct(panel, second) == result["tiers"]
    if calls:
        m, i = calls[-1]
        rows[m][i] = "?"
        assert direct(panel, {m: "".join(cs) for m, cs in rows.items()}) is None
    return result, mask, calls


def cyclic(panel, second):
    names = sorted(second)
    n = len(names)
    order = sorted(
        range(len(panel["uids"])), key=lambda i: sha256(panel["uids"][i].encode()).digest()
    )

    def forced(count):
        visible = {m: set(order[: (count + n - i - 1) // n]) for i, m in enumerate(names)}
        return direct(
            panel,
            {
                m: "".join(c if i in visible[m] else "?" for i, c in enumerate(s))
                for m, s in second.items()
            },
        )

    low, h = -1, n * len(order)
    while h > low + 1:
        mid = (low + h) // 2
        if forced(mid):
            h = mid
        else:
            low = mid
    return h


def ambiguity(panel, second, missing, tiers):
    bounds = {}
    for m, s in second.items():
        row = Profile(panel["first"][m], s, 3)
        z = missing[m]
        assert z <= s.count("2") + panel["first"][m].count("2")
        bounds[m] = Fraction(row.p - z, row.d + 4 * z), Fraction(row.p + 5 * z, row.d + 4 * z)
    todo = set(bounds)
    for tier in tiers:
        todo -= set(tier)
        if len(tier) > 1 and any(missing[m] for m in tier):
            return False
        if any(bounds[m][0] <= bounds[t][1] for m in tier for t in todo):
            return False
    return True


def run(data, name, options, destination):
    source = data["judges"][name]
    if options == "pad":
        source = source["extra"]
    if options in ("alternative", "intersection"):
        source = source["extra"][options]
    members = sorted(source["first"])
    top = {"one": 1, "ten": 10}.get(options, 5)
    if len(members) < top:
        return None
    reverse = options == "reverse"
    first, second = [
        {m: source[part][m] for m in members}
        for part in (["second", "first"] if reverse else ["first", "second"])
    ]
    panel = dict(
        uids=source.get("uids", data["uids"]),
        first=first,
        weight=1 if options == "equal" else 3,
        top=top,
    )
    main, mask, calls = record(panel, second, "sided")
    stats = {
        policy: record(panel, second, policy)[0]["reverse_calls"]
        for policy in ("neutral", "loss", "peers")
    }
    stats.update(sided=len(calls), full=main["maximum"], cyclic=cyclic(panel, second))
    tiers = main["tiers"]
    digest = validate(panel)
    output = dict(panel_sha256=digest, tiers=tiers, first=main["original"], costs=stats)
    if options in ("main", "pad"):
        missing = {m: source["missing"][m] for m in members}
        output.update(
            missing=sum(missing.values()), stable=ambiguity(panel, second, missing, tiers)
        )
    if options == "main":
        for key, table in [("hindsight", second), ("disclosed", mask)]:
            stats[key], witness = minimum(panel, table, tiers)
            assert direct(panel, witness) == tiers
            assert stats[key] == sum(len(s) - s.count("?") for s in witness.values())
            assert all(
                c == "?" or c == s
                for m, row in witness.items()
                for c, s in zip(row, table[m], strict=True)
            )
            if name == MAIN:
                dump(
                    destination / (key + ".json"),
                    dict(panel_sha256=digest, visible=witness, tiers=tiers),
                )
        assert stats["hindsight"] <= stats["disclosed"] <= stats["sided"]
        output["hash_controls"] = [
            schedule(
                dict(panel, uids=[f"{j}.{u}" for u in panel["uids"]]),
                "neutral",
                lambda m, i: second[m][i],
            )["reverse_calls"]
            for j in range(10)
        ]
        output["met"] = (
            10 * stats["sided"] <= 9 * stats["neutral"] and 10 * stats["sided"] <= 7 * stats["full"]
        )
        output["trace_sha256"] = sha256(
            json.dumps(calls, separators=(",", ":")).encode()
        ).hexdigest()
        if name == MAIN:
            dump(destination / "panel.json", panel)
            dump(destination / "reverse.json", dict(panel_sha256=digest, second=second))
    print(
        name,
        options,
        len(members),
        stats,
        "change",
        main["original"] != tiers,
        "stable",
        output.get("stable"),
        flush=True,
    )
    return output


def study(folder):
    data = json.loads((folder / "data.json").read_bytes())
    results = {}
    for name in sorted(data["judges"], key=lambda s: (s != MAIN, s)):
        results[name] = {
            o: run(data, name, o, folder) for o in ["main", "one", "ten", "equal", "reverse", "pad"]
        }
        for o in ("alternative", "intersection"):
            if o in data["judges"][name]["extra"]:
                results[name][o] = run(data, name, o, folder)
    wins = sum(
        v["main"]["costs"]["sided"] < v["main"]["costs"]["neutral"]
        for name, v in results.items()
        if name != MAIN
    )
    dump(
        folder / "results.json",
        dict(judges=results, transfers=wins, met=bool(results[MAIN]["main"]["met"] and wins >= 3)),
    )
    print(sha256((folder / "results.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    study(p.parse_args().folder)
