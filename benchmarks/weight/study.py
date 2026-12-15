"""Prospective weight audit and retrospective missing-grade sensitivity."""

import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path

from prepare import save
from verify import read, verify
from reprocheck import swap
from reprocheck import weight as w

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "swap"


def robustness(rows, k):
    # g[i,j] > 0 iff even the worst grade for i beats the best grade for j.
    gaps = {
        (i, j): w.difference(a[0], b[1]) for i, a in rows.items() for j, b in rows.items() if i != j
    }
    cuts = sorted({w.ONE, w.THREE} | {x for poly in gaps.values() for x in w.roots(poly)})

    def status(x):
        best = dict.fromkeys(rows, 1)
        worst = best.copy()
        for (i, j), p in gaps.items():
            c = x.sign(p)
            if c > 0:
                best[j] += 1
            if c < 0:
                worst[i] += 1
        return dict(
            winner=not any(best[m] == 1 < worst[m] for m in rows),
            members=not any(best[m] <= k < worst[m] for m in rows),
            order=not any(best[m] <= k and best[m] != worst[m] for m in rows),
        )

    events = []
    length = dict.fromkeys(["winner", "members", "order"], 0)
    prev = None
    for i, x in enumerate(cuts):
        at = status(x)
        y = cuts[i + 1] if i + 1 < len(cuts) else None
        after = status(w.between(x, y)) if y else None
        if prev != at or at != after:
            events.append(dict(weight=x.text(), at=at, after=after))
        if after:
            for label, v in after.items():
                length[label] += v * (y.floor(96) - x.floor(96))
        prev = after
    return dict(
        events=events,
        stable_ppm={k: round(Fraction(v * 1000000, 1 << 97)) for k, v in length.items()},
    )


def diagnostic(data, k):
    rows = {}
    missing = 0
    for m, s in data["first"].items():
        n = data["missing"][m]
        joint = s + data["second"][m]
        assert joint.count("2") >= n
        if "slots" in data:
            slots = data["slots"][m]
            assert len(set(slots)) == len(slots) == n
            assert all(joint[j // 2 + len(s) * (j % 2)] == "2" for j in slots)
        rows[m] = w.bounds(joint.replace("2", "?", n))
        missing += n
    return dict(count=missing, **robustness(rows, k))


def describe(events, rows, k):
    def freeze(tiers):
        return tuple(map(tuple, tiers))

    ends = {freeze(events[i]["at"]) for i in [0, -1]}
    grid = {freeze(w.order(rows, k, w.rational(Fraction(i, 10)))) for i in range(10, 31)}
    regions = {freeze(e["after"]) for e in events[:-1]}
    isolated = {freeze(e["at"]) for e in events} - regions
    forced = sorted(
        {m for prefix in isolated | regions for group in prefix if len(group) > 1 for m in group}
    )
    return dict(
        forced=forced,
        regions=len(regions),
        isolated=len(isolated),
        endpoint_missed_regions=len(regions - ends),
        endpoint_missed_isolated=len(isolated - ends),
        grid_missed_regions=len(regions - grid),
        grid_missed_isolated=len(isolated - grid),
        tangencies=[
            e["weight"] for j, e in enumerate(events[1:-1]) if events[j]["after"] == e["after"]
        ],
    )


def inputs(data, k=5):
    panel = dict(uids=data["uids"], first=data["first"], weight=3, top=k)
    rev = dict(panel_sha256=swap.validate(panel), second=data["second"])
    return panel, rev


def compact(result):
    return dict(
        count=result["reverse_calls"],
        prefixes=Counter(m for m, _, _ in result["session"]["replies"]),
    )


def run(data, k=5, published=None):
    panel, rev = inputs(data, k)
    uids, first, second = panel["uids"], panel["first"], rev["second"]
    rows = {m: w.bounds(s + second[m])[0] for m, s in first.items()}
    events = w.diagram(rows, k)
    n = len(uids)
    full = n * len(rows)
    out = dict(models=len(rows), uids=n, full=full, events=events, **describe(events, rows, k))
    out["mandatory"] = n * len(out["forced"])
    examples = {}
    for policy in ("loss", "neutral"):
        r = w.audit(panel, policy, reverse=rev)
        assert r["finished"] and r["events"] == events
        verify(panel, r, rev)
        assert r["total_calls"] >= out["mandatory"]
        log = r["session"]
        partial = w.audit(panel, policy, session=dict(log, replies=log["replies"][:-1]))
        assert not partial["finished"]
        verify(panel, partial, rev)
        out[policy] = dict(**compact(r), before=partial["witness"])
        if policy == "loss":
            examples = dict(panel=panel, reverse=rev, report=r, partial=partial)
    united = {m: ["?"] * n for m in rows}
    pos = {uid: i for i, uid in enumerate(uids)}
    for t in [1, 3]:
        p = dict(panel, weight=t)
        r = swap.audit(p, "loss", reverse=dict(rev, panel_sha256=swap.validate(p)))
        assert r["tiers"] == events[0 if t == 1 else -1]["at"]
        out["w" + str(t)] = compact(r)
        for m, uid, c in r["session"]["replies"]:
            united[m][pos[uid]] = c
    prior = r["session"]
    if published:
        old = w.audit(panel, prior=published, reverse=rev)
        verify(panel, old, rev)
        assert old["finished"] and old["events"] == events
        out["published_replay"] = dict(
            policy=published["policy"], original=old["previous_calls"], extra=old["reverse_calls"]
        )
    upgraded = w.audit(panel, prior=prior, reverse=rev)
    verify(panel, upgraded, rev)
    assert upgraded["finished"] and upgraded["events"] == events
    out["extra"] = compact(upgraded)
    out["reuse_total"] = upgraded["total_calls"]
    out["point_max"] = max(out["w1"]["count"], out["w3"]["count"])
    result = w.certificate(panel, {m: "".join(s) for m, s in united.items()})
    assert not result["finished"] or result["events"] == events
    out["union"] = dict(
        count=full - sum(s.count("?") for s in united.values()),
        finished=result["finished"],
        witness=result["witness"],
    )
    out["both_passes"] = full + out["loss"]["count"]
    out["missing"] = diagnostic(data, k)
    return out, examples


def toy():
    return dict(
        uids=[f"i{i}" for i in range(6)],
        first=dict(A="432111", B="440011"),
        second=dict(A="331111", B="440111"),
        missing=dict(A=0, B=0),
    )


def aggregate(panels):
    full = sum(r["full"] for r in panels)
    calls = sum(r["loss"]["count"] for r in panels)
    point = sum(r["point_max"] for r in panels)
    return dict(
        panels=len(panels),
        full=full,
        calls=calls,
        both_passes=calls + full,
        point_max=point,
        saved_20=5 * calls <= 4 * full if full else None,
        overhead_10=10 * calls <= 11 * point if point else None,
        neutral=sum(r["neutral"]["count"] for r in panels),
        union=sum(r["union"]["count"] for r in panels),
        union_ok=sum(r["union"]["finished"] for r in panels),
        w3_ok=sum(r["extra"]["count"] == 0 for r in panels),
        extra=sum(r["extra"]["count"] for r in panels),
        mandatory=sum(r["mandatory"] for r in panels),
    )


def study(folder, dest):
    fresh = read(folder / "v2.json")
    old = read(OLD / "data.json")
    panels = {
        **fresh,
        **{"v0.1/" + tag: dict(d, uids=old["uids"]) for tag, d in old["judges"].items()},
    }
    dest.mkdir(exist_ok=True, parents=True)
    results = {}
    for tag, d in panels.items():
        published = read(OLD / "session.json") if tag == "v0.1/gpt-4-1106-preview" else None
        r, examples = run(d, published=published)
        results[tag] = r
        print(
            tag,
            *[r[z]["count"] for z in ("loss", "neutral", "w1", "w3", "union", "extra")],
            r["full"],
            r["union"]["finished"],
            len(r["events"]) - 2,
            r["missing"]["stable_ppm"],
            flush=True,
        )
        if published:
            for name, v in examples.items():
                save(dest / (name + ".json"), v)
    example, _ = run(toy(), 1)
    save(dest / "toy.json", dict(data=toy(), result=example))
    groups = dict(
        primary=[r for tag, r in results.items() if "/hard_prompt/" in tag],
        secondary=[r for tag, r in results.items() if tag in fresh and "/hard_prompt/" not in tag],
        legacy=[r for tag, r in results.items() if tag not in fresh],
    )
    summary = {tag: aggregate(rows) for tag, rows in groups.items()}
    print(summary)
    save(dest / "results.json", dict(panels=results, summary=summary))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("--data", type=Path, default=HERE)
    args = p.parse_args()
    study(args.data, args.dest)
