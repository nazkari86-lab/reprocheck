# How much loss of pairing can a comparison tolerate?

The [primary analysis](../linkage/) assumes that both prediction columns still
refer to the same images in the same order. Here the two predictions may have
lost that link in up to **k unknown original classes**. Inside such a class
either column can be matched independently to the same list of revised label
sets. Classes, prediction multisets, vocabulary, coverage and all label slots
remain fixed. This relaxation does not cover missing rows or transfers between classes.

## What changes on the public panel

The [secondary protocol](protocol.json) was recorded locally after the original
study and before calculating this curve. The data are familiar and comparisons
reuse predictors. There is no external preregistration, probability of corruption
or independent test population.

| Maximum unpaired classes | Strict orders among 5,151 | Added over 774 | Strict orders among 4,186 distinct-column pairs |
|---:|---:|---:|---:|
| 0 | 1,622 | 848 | 1,299 |
| 1 | 1,604 | 830 | 1,284 |
| **10** | **1,515** | **741** | **1,212** |
| 50 | 1,263 | 489 | 1,012 |
| 100 | 1,097 | 323 | 876 |
| 250 | 890 | 116 | 706 |
| 500 | 792 | 18 | 630 |
| 1,000 | 774 | 0 | 613 |

At ten classes, **741 / 848 = 87.38%** of the extra strict decisions remain.
After retaining only the first of each distinct prediction vector, 599 of
686 remain. A strict order is guaranteed separately for each pair. The classes
that remove one guarantee need not affect a different pair. The 107 lost
guarantees at ten classes do not count observed reversals.

**Columns 1 minus 6.** With intact pairing the upper endpoint is −1,617 hits.
It is −3 at k = 115 and +6 at k = 116. The first 115 classes here mean the
115 largest possible increases, regardless of their position. For 1 minus 4,
both winners are already possible at k = 0.

## Why the calculation is exact

In block b write [l, h] for the shared interval and [L, H] for the independent
interval. The independent lower endpoint is the minimum hits of A minus the
maximum of B. It can be reached by letting the columns permute separately.
The upper endpoint follows by reversing the roles. Empty label sets stay in
the permutations and yield zero hits for both columns.

Releasing a block reduces the lower bound by d = l − L and raises the upper
bound by e = H − h. Both are nonnegative because keeping the pairing is
permitted. For a fixed set of released blocks, concatenate the optimizing
assignments in all blocks. Their contributions add and attain the two endpoints.
No set of at most k blocks can remove more than the k largest d values or add
more than the k largest e values. Choosing those blocks reaches the respective
bound. **Sort each side independently.** One set need not attain both extrema.
After the within-block assignments, sorting and prefix sums take O(B log B)
time and O(B) memory for B blocks.

This is an application of a cardinality budget as in [Bertsimas and Sim,
The Price of Robustness (2004)](https://doi.org/10.1287/opre.1030.0065).
The specific inputs here are the differences between paired and independent
assignment endpoints. The budget counts whole blocks at equal cost. It does
not count row edits or tell a reviewer the optimal order for restoring IDs.

## Try the installed tool

```sh
reprocheck link-stress --rows examples/shared-three.csv
```

The [three-row example](../../examples/shared-three.csv) has [1, 1] at k = 0.
Unpairing the second block allows [−1, 3]. The output includes the input digest,
the number of retained images and a curve for every budget. Block numbers start
at 1 in order of first appearance. Equal losses use that same order.

* `first_loss` is 0 when the initial order is not strict, null if it is always
  strict, or the first budget at which a tie or opposite lead is possible.
* `critical_blocks` gives one smallest set that can remove the initial strict
  lead. The list is empty for 0 and null. It does not identify actual errors.
* A `link-verify` certificate checks the ordinary shared endpoints at k = 0.
  For other budgets use the replay below. The exported sensitivity JSON is
  an analysis, not an independently certified stress curve.

## Reproduction

From a checkout, use the Python standard library to replay the archived
histograms. The same check runs in CI and compares the Studio data byte for byte.

```sh
python -B benchmarks/pairing_stress/replay.py
```

[profiles.csv](profiles.csv) gives each pair's lower losses and upper gains
as decreasing `impact:count` bins over 1,000 classes. The group identities
are discarded. [thresholds.csv](thresholds.csv) reports the first loss for
each one-based pair, using `all_strict` for null. [curve.csv](curve.csv)
gives both denominators across all budgets. Replay checks pair order, counts,
nonnegative losses, their sums against both original intervals and exact
table contents. Replaying summaries cannot establish that the histograms
came from the claimed input files.

For full reconstruction follow the [pinned environment and acquisition
instructions](../linkage/README.md#reproduction-and-checks), install ReproCheck,
and run the following.

```sh
python -B benchmarks/pairing_stress/rebuild.py --raw inputs/base --selector inputs/base
python -B benchmarks/pairing_stress/replay.py
python -m pytest tests/test_link_stress.py tests/test_studio_stress.py
```

Rebuild checks source digests, recomputes all block endpoints in C++ and
checks their totals against the existing 5,366 intervals including controls.
It compares 8,000 block intervals to full square SciPy assignments for
pairs (1,6), (1,4), (59,60) and five individual columns, then compares all
1,001 budgets on each of those three pairs against the production Python
implementation. These solvers share the source panel. The tests also check
small synthetic inputs against exhaustive permutation and subset enumeration.

## Browse every pair offline

Open [Explore.html](../../docs/infomatrix/Explore.html) from the checkout.
It contains the archived paired bounds, threshold and both loss histograms
for each of the 5,151 pairs. The plot expands the two histograms in
descending order and sums their first k values. Swapping columns reverses
the signs and exchanges endpoints. Each comparison occurs twice in the
matrix but counts once in the total. Sorting by wins minus losses at k = 0
is only for display. A blank diagonal excludes self-comparisons.

Use the selectors or click the matrix. Arrow keys move the selection.
Download a CSV of all 1,001 intervals for the selected orientation.
The explorer is a companion to the v0.61.0 study. Rebuild with
`python benchmarks/pairing_stress/explorer.py --write` and omit
`--write` to check for stale data.
