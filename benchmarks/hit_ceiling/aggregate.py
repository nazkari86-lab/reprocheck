"""Exact accounting shared by the two implementations."""

from collections import defaultdict
from fractions import Fraction

METHODS = ("silence", "full", "pool", "fixed1", "cap0", "cap1", "cap2", "both1")
COLUMNS = (
    "pairs",
    "forced",
    "max_forced",
    "lo",
    "twice",
    "hi",
    "max_vote",
    "max_uniform",
    "uniform_upper",
    "output_count",
    "expected_pairs",
)


def aggregate(panels):
    tasks = defaultdict(list)
    for name, stats in panels.items():
        tasks[name.split("/")[0]].append(stats)
    results = {}
    for method in METHODS:
        outcomes = {}
        for name, blocks in tasks.items():
            cols = {k: [block[method][i] for block in blocks] for i, k in enumerate(COLUMNS)}
            outcomes[name] = dict(
                panels=len(blocks),
                pairs=sum(cols["pairs"]),
                expected_pairs=str(sum(map(Fraction, cols["expected_pairs"]))),
                forced=sum(cols["forced"]),
                any_forced=sum(x > 0 for x in cols["max_forced"]),
                lo=sum(cols["lo"]),
                twice=sum(cols["twice"]),
                hi=sum(cols["hi"]),
                realized_over=sum(x > 1 for x in cols["hi"]),
                possible_over=sum(x > 1 for x in cols["max_vote"]),
                uniform_over=sum(x > 1 for x in cols["max_uniform"]),
                uniform_realized_over=sum(x > 1 for x in cols["uniform_upper"]),
                max_vote=max(cols["max_vote"]),
                max_uniform=max(cols["max_uniform"]),
                max_realized=max(cols["hi"]),
                outputs=sum(cols["output_count"]),
            )
        total = {
            k: (max if k.startswith("max_") else sum)(v[k] for v in outcomes.values())
            for k in next(iter(outcomes.values()))
            if k != "expected_pairs"
        }
        for k, p in (("coverage", "pairs"), ("expected_coverage", "expected_pairs")):
            total[k] = str(
                sum(Fraction(v[p]) / (6 * v["panels"]) for v in outcomes.values()) / len(tasks)
            )
        results[method] = dict(total=total, tasks=outcomes)

    def coverage(m):
        return Fraction(results[m]["total"]["coverage"])

    gap = coverage("cap1") - coverage("fixed1")
    return dict(
        methods=results,
        difference=str(gap),
        gain_target=gap >= Fraction(1, 20),
        retention_target=2 * coverage("cap1") >= coverage("pool"),
        more_tasks=sum(
            results["cap1"]["tasks"][n]["pairs"] > results["fixed1"]["tasks"][n]["pairs"]
            for n in tasks
        ),
    )
