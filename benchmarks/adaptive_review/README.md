# Stopping and retained evidence in a shared ranking audit

Technical record for ReproCheck 0.56.0, prepared with AI assistance. All
numbers below are reproducible software results. No independent trial with
reviewers was conducted. The primary input, including the support and
all single-action witnesses, was known during design.

## Decision problem

An answer to a review request applies to every model and translation at
once. Keep an old key or apply its listed intervention. The target is the
**complete vector of pairwise hit-count signs**, including ties. A query
costs one. Choices are allowed in every combination. We require zero error
on every assignment. The prior only determines which assignment paths are
weighted most heavily in planning. It is never used to authorize a stop.

The [previous audit](../errata/README.md) documents the source files,
terms, identity matching and counterfactual actions. Its 50 disputed items
reduce to 21 genuinely pivotal decisions across five sensitive comparisons.
All other signs are constant. A second panel uses the 13 historical key
changes projected onto archived translations, with five pivotal decisions.
The factual validity of transferring either list across languages remains
open. Changing which interventions are allowed changes the problem.

The local Git record fixes the [primary comparison](protocol.json) in
`799e580`, the [transfer](transfer_protocol.json) in `7886f72`, and both
[forecasts](forecast.json) and the [tie diagnostic](ties.json) in `e4fa05d`
before scoring the archived votes. Scored tables are in `c838885`.
This is local sequencing, without independent blinding or a public registry.
[Evidence compression](evidence.py) is an **exploratory** analysis added
after those results. No policy was chosen using its measured cost.

## Exact results

| Decisions and common probability of applying | Adaptive optimum | Best fixed priority with free skips | Minimax depth |
|---|---:|---:|---:|
| 50 proposed, 25% | 8.77257 | 8.84484 | 21 |
| 50 proposed, 50% | 10.04980 | 10.04980 | 21 |
| 50 proposed, 75% | 9.73469 | 9.98665 | 21 |
| 13 historical, 25% | 3.06641 | 3.13672 | 5 |
| 13 historical, 50% | 3.81250 | 3.81250 | 5 |
| 13 historical, 75% | 3.88672 | 4.00391 | 5 |

The primary target of a 5% saving over the best skipping order **failed**.
The exact means are both 10291/1024. Free skipping and stopping already
reduce the nominal 21 to this mean under a fair independent prior. All
21 may still be necessary. Under the fixed fair adaptive policy, changing
the evaluation rate to 25% or 75% gives 10.86340 at 25%
and 10.08040 at 75% (see the exact table in plans.json). A different
choice of optimal tree can behave differently under a misspecified prior.
The full distributions, including both endpoint assignments and all nine
design/evaluation combinations per mode, are in [plans.json](plans.json).
The histograms of the two selected fair policies coincide on the primary
panel. Equal expected costs alone do not imply equal histograms.

## Retrospective transfer

The [Baan et al. snapshot](https://github.com/jsbaan/calibration-on-disagreement-data/tree/990e81cacadac5d0268160d1c02bad19d4ddb9a3)
and [ChaosNLI](https://aclanthology.org/2020.emnlp-main.734/) were used
earlier in [a different comparison](../double_release/README.md).
Here each of the 3,083 joined disputed examples has 100 published votes.
Withdraw a row if at most 50 votes support its original label. This is a
policy choice. Disagreement does not establish error. All five SNLI and
three matched MNLI runs enter. Run IDs are seeds, not separate architectures.
All SNLI cases joined, 30 MNLI cases were unmatched. Both named splits
originate from development data. Original authors' terms apply.
There are no sentences, raw ballots, original UIDs or full probability
vectors in the compact derivative files.

Within each split, group by a fixed digest order into successive batches
of nine and keep the last partial group. Compare every pair of retained
hit counts within each batch, including all-zero ties. All costs count
review decisions. The hypothetical preview uses fair independent bits.
The replay uses flags obtained from votes. Nothing here estimates staff
time, generalization to a new corpus or a full-corpus ranking.

| Split | Rows | Batches | Fixed set | Fair adaptive / priority | Realized adaptive / priority | W / T / L |
|---|---:|---:|---:|---:|---:|---:|
| SNLI test | 785 | 88 | 222 | 218.65625 / 218.78125 | 216 / 217 | 1 / 87 / 0 |
| MNLI test | 789 | 88 | 228 | 209.4375 / 210.125 | 208 / 210 | 2 / 86 / 0 |
| SNLI dev | 729 | 81 | 210 | 205.15625 / 205.15625 | 203 / 203 | 0 / 81 / 0 |
| MNLI dev | 780 | 87 | 193 | 181.5 / 181.6875 | 180 / 180 | 0 / 87 / 0 |

The prespecified strict inequality on test held, 424 < 427 (0.70%).
Development tied at 383. Only one of 176 test groups forces a win across
all fair-optimal tie choices. 154 force a draw, none force a loss, and
21 depend on the choice. Realized ranges for fair-optimal policies are
413–432 versus 415–435 on test, and 373–390 for both on development.
They are hindsight extrema. No single rule is promised to reach them on
fresh data. Uniform random priority with free skips costs 5161/12 on test
and 4619/12 on development in expectation over permutations at the recorded
answers. [bounds.json](bounds.json) stores each batch as paid adaptive,
paid priority, minimum and maximum adaptive, minimum and maximum priority,
then the exact random-order expectation.

In SNLI test batch 39 (one-based), the adaptive path is 3, 5, 4, 7, 9.
Fixed priority asks 1, 3, 4, 5, 7, 9. Positions 2, 6 and 8 affect all
systems equally. With those positions kept, retaining position 1 gives
scores (3,5,5,5,5) and dropping it gives (3,4,4,4,4). The order is
identical. Both optimum families force these respective **lengths** on
this assignment. Their expected lengths are 376/64 and 380/64.

## How the independent calculation works

The planner uses [signed gap vectors](../../src/reprocheck/adaptive_review.py).
The verifier recomputes pivotal sets from scores and reachable sums, then
uses complete labeled truth tables instead. Neither shares code with the
other. Both run locally.

1. Fix nonpivotal bits to keep for a comparison. Each such bit has equal
   outputs under both choices for *every* assignment of the others, so
   removing them successively preserves the output. Connect each remaining
   bit to the signs it can change. Components can be solved separately.
   Conditioning on external bits leaves the same product prior inside each
   component. Any interleaving must therefore pay each component's optimum
   in expectation. For minimax, maintain each component's residual optimal
   depth. The adversary can select a child reducing that sum by at most
   one at each step. Concatenating optimal policies attains both separate
   lower bounds for their respective objectives.
2. Group equal signed columns. Within a group the sufficient state is the
   number left and the number already accepted. The bound for a size-n
   group is (n+1)(n+2)/2. For the primary instance, three components have
   4, 12 and 5 bits, giving 531,765 labeled ternary states in total.
   Symmetry and terminal pruning visit 25 + 17,010 + 141 = 17,176.
   The solver refuses a sum of bounds above 250,000 or a sign-weighted
   sum above 2,000,000. It makes no approximate fallback.
3. A sign is fixed exactly when its low and high attainable gaps have the
   same sign. For one queried bit, each output coordinate is monotone
   in a fixed direction over all assignments of the other bits. Therefore
   equality of both children's sums of signs is equivalent to pointwise
   equality in that coordinate. Discard actions irrelevant in every
   coordinate. For common independent probability a/(a+b) of applying,
   store the expected cost times (a+b)^u for u unknown bits. A nonterminal
   state pays (a+b)^u plus the minimum over queries
   of (b × keep child + a × apply child). Minimax uses one plus the
   smallest maximum child depth. Equal primary costs prefer the smaller
   maximum of the two child minimax optima, then the first group. This
   tie rule does not imply secondary optimization of the chosen tree's
   worst path. Minimax is a separate policy.
4. Fixed priority here can skip **any** currently irrelevant bit at zero
   cost before continuing. Once irrelevant it stays irrelevant under any
   restriction of other bits. Virtual answers to skipped questions hence
   cannot change payment for a later question. At prefix S the price of
   appending i is the probability that i is still relevant after all of
   S. Sum over assignments of S with binomial weights within types. Minimize
   the sum on the subset lattice, taking the lexicographically first
   type sequence on ties. Use ascending IDs inside a group. This baseline
   may skip tests even when the complete answer is still unknown.
5. The checker colors each vertex of a labeled cube by its whole vector
   of outcomes. At a partial assignment take the union of the incident
   changing edges over all its completions and intersect with unassigned
   directions. These are precisely the payable queries. It recomputes
   both optima and minimax, validates all paths, and propagates best and
   worst recorded costs over **all** optimal edges on the actual assignment.
   In a uniform permutation a particular prefix *set* of size k followed
   by a specified bit has probability k!(n-k-1)!/n!. Irrelevant coordinates
   can be removed without changing the uniform order of the rest.

These tools build on known [stochastic function evaluation](https://arxiv.org/abs/2208.03810),
[decision diagram optimization](https://arxiv.org/abs/2606.24672) and
[ordered path-length minimization](https://ag-rn.tzi.de/doc/work/minimization-path-related-iwls05.pdf).
The contribution tested here is the implementation and paired comparison
for shared interventions across a vector of tied rankings. No algorithmic
priority is claimed.

## After the search

A retained set fixes the result iff it intersects the set of changed
bits of **every** assignment giving a different result relative to one
consistent completion. [evidence.py](evidence.py) marks all these XOR
masks and computes their upward closure. A subset is sufficient iff its
complement contains no marked difference. Enumerating subsets by increasing
size gives a minimum within the actual trace. The browser checks endpoint
signs directly instead. The proof alone certifies sufficiency and that
removing any one bit breaks it. Checking minimum size within a trace
requires the full trace. Neither authenticates the decisions.

| Scenario | Queried | Shortest within trace | Shortest with every answer known |
|---|---:|---:|---:|
| Primary keep all | 14 | 9 | 8 |
| Primary apply all | 11 | 10 | 10 |
| History keep all | 2 | 2 | 2 |
| History apply all | 5 | 3 | 3 |
| Test adaptive / priority | 424 / 427 | 413 / 413 | 413 |
| Dev adaptive / priority | 383 / 383 | 373 / 373 | 373 |

The last column grants hindsight access to all answers. It is a lower
bound on path length, not an executable policy. Matching it after
compression in these batches does not imply that every trace permits this.
[evidence.json](evidence.json) includes the evidence IDs and flags.
The real-vote files use zero-based positions. The browser adds one.

## Reproduce

From the repository root with the package installed, Python 3.11 or later.
The first two checks are offline using only the standard library.

```sh
python3 -I -S -B benchmarks/adaptive_review/check.py
python3 -I -S -B benchmarks/adaptive_review/evidence.py
python3 benchmarks/adaptive_review/study.py
python3 benchmarks/double_release/fetch.py /tmp/rc-votes
python3 benchmarks/adaptive_review/transfer.py /tmp/rc-votes
python3 benchmarks/adaptive_review/transfer.py /tmp/rc-votes --reveal
```

The fetcher checks 19 pinned upstream files. Follow the earlier
[panel instructions](../errata/README.md) for raw MMLU-ProX provenance.
For the compact bundle see [the Russian guide](README-RU.md).
The command `order-session` accepts [the original panel schema](../errata/README.md),
`--policy adaptive|priority|minimax`, `--percent` from 1 to 99,
an optional panel SHA-256, and `--decide ID keep|apply`. Use `--save`
with a new path and `--session` to resume. The browser and evidence
checker accept only the two pinned cases at 25, 50 and 75 percent.
Only pass public data or use a private directory.
