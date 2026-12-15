# One incorrect reading in a ranking audit

Technical verification record for 0.57.0. The computations, experimental
design, software and descriptions here were prepared with AI assistance.
This is an offline retrospective exercise on fixed public inputs. No
independent human evaluation, field error rate or labor cost is reported.

## What the guarantee means

The target is the vector of every pairwise sign in every scope, including
ties. See the [shared panel contract](../errata/README.md) and the
[earlier exact review study](../adaptive_review/README.md). A disputed item
has exactly two dispositions. The same disposition is applied across all
models and translations. Each item has a fixed unknown answer. At most
one binary **reply**, anywhere in the entire session, can be wrong.
The user may reread a source. The promise includes rereads. An error in
the underlying answer key, a permanent bias repeated twice, a forged
record or several erroneous replies can invalidate the interpretation.
The software never authenticates these inputs.

The [local design](protocol.json) was recorded at `fe7bfc6`, followed by
the [vote stress design](stress.json) at `44870bf`, [policies](policies.json)
at `311f418` and results at `33ea535`. The [numbered ballot extension](ballot_protocol.json)
was fixed at `ce07b45` after observing the resampling failures and before
costing the new rule. The inputs, original outcomes, earlier methods and
aggregate tables were already known. These records document ordering of
local work. There is no external registration, blind holdout or novelty claim.

Prior work includes [Dagan et al. on search with adversarial lies](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ITCS.2021.1),
including delayed verification, and [stochastic Boolean function evaluation](https://arxiv.org/abs/2606.24672).
The first maximizes expected cost over permitted adversaries. We optimize
the expectation on **clean paths only** subject to exact correctness under
a single bad reply. Each query reads an individual bit, and the output
can be a vector of ranking relations. This is a specific finite problem.
We do not claim optimal expected cost under errors or minimum worst depth.

## A finite optimality argument

Let a partial assignment S contain one observation per distinct bit. Call
an observation critical when removing it leaves the output undetermined.
If the output is determined, let C(S) be the number of critical observations.

**Lower bound.** On truthful paths of any correct strategy, simulate each
repeat using the first answer. This gives a tree of fresh queries. At a
leaf S the output must be fixed. Each critical bit must have been read at
least twice. Otherwise an assignment agreeing with all the other observed
bits, with a different output, could produce exactly that transcript with
one lie. Its cost on this clean path is at least |S| + C(S).

**Attainment.** Ask the fresh questions and then repeat each critical
observation once. If all agree, every possible assignment under the
promise agrees on the repeated bits. It can disagree on at most one
other observed bit. By definition erasing that bit still forces the
output. If two readings disagree, they consume the sole error. Read that
same bit a third time, retain the third answer, trust all other unique
observations, and answer any outstanding comparisons by asking additional
fresh questions. No statistical confidence is used to stop.

**Planning.** A clean fresh bit is an independent fair coin for this design.
The recurrence minimizes C(S), when available, and one plus the mean
child cost of asking any fresh bit. Asking a new bit after ordinary
determination is allowed. It could replace several confirmations. We
can stop immediately at C(S) ≤ 1. Use exact integer numerators scaled by
two to the power of the number of unseen variables. On ties stop first,
then take the first column class in the previous deterministic order.
Group equal signed columns by counts left and accepted. Critical counts
follow by shifting both attainable gap endpoints after flipping each
observed bit type. A tie counts as a separate outcome.

The stronger control lexicographically minimizes the pair consisting of
clean discovery cost and total cost with **immediate selective confirmations**
on the ordinary terminal set. Its first coordinate is the optimal unprotected
mean. Another control retains the previous 0.56 tree and appends necessary
repeats. Doubling all ordinary questions, breaking a conflict with a third,
has exactly twice the unprotected mean on clean paths.

Distinct connected components share no influential variables or output
coordinates. Conditioning on external input bits gives a strategy for one
component. The clean product distribution is unchanged. Lower bounds add
in expectation and concatenation attains the sum. For a global audit all
discovery precedes confirmation, in first-observed order. After a conflict
the recovery rule uses the smallest remaining ID among unresolved signs.
Later components need no confirmation. For n pivotal bits the upper bounds
are 2n clean and 2n+1 with one fault. Worst faulty depths do not simply add.

## Measurements

| Panel | Ordinary | Double all | Prior + selective | Best ordinary + selective | Protected optimum | Max clean / one fault |
|---|---:|---:|---:|---:|---:|---:|
| 50 proposed edits | 10.04980 | 20.09961 | 17.93774 | 17.93579 | 17.90454 | 42 / 43 |
| 13 historical transfers | 3.81250 | 7.62500 | 6.93750 | 6.93750 | 6.87500 | 10 / 11 |

Both panels preserve 630 comparisons. The primary saving against the
stronger control is 0.1742%, below 5%. On the 21-bit support the new
numerator is 37,548,544 and the control's is 37,614,080 over 2,097,152.
The first numerator is also the number of assignment and single-fault
position combinations. There are 32,666,624 conflicts and 4,881,920
undetected errors with the same final output. A fault must occur on a
clean prefix. Injecting at each position along each clean transcript thus
covers all single deviations, including a bad repeat. [check.py](check.py)
uses labeled ternary states and colors of complete truth assignments,
without the grouped solver. The exhaustive calculation is componentwise.
A fault affects only its own component. Clean transcripts of other components
supply the multiplicities, with later confirmations skipped after conflict.
These are equivalence classes of scenarios, not 37 million full CLI runs.

For the 344 previous vote panels the test clean-design means sum to
846.546875 protected and 846.671875 for the strong control. Development
gives 765.125 and 765.25. On the archived full-count decisions, actual
protected replies total 837 and 756 with 424 and 385 fresh requests.
Each block is a new audit with its own single-fault promise.

## Why treating a fresh vote as a reread fails

Reuse the original [Baan et al. snapshot](https://github.com/jsbaan/calibration-on-disagreement-data/tree/990e81cacadac5d0268160d1c02bad19d4ddb9a3)
and [ChaosNLI](https://aclanthology.org/2020.emnlp-main.734/) inputs.
The [source and join checks](../double_release/README.md) include 16 prediction
files, two vote archives and a mapping file used as inert data. Keep all
1,514 matched SNLI and 1,569 matched MNLI cases. Thirty MNLI entries did
not join. Test and development both originate in development sets.
Use the previously fixed SHA order, retain all final partial groups, and
compare all hit counts for five or three runs per group. Old-key support
above 50 of 100 keeps the row. Other rows are removed. This is a chosen
majority rule. It does not establish objective correctness.

[votes.py](votes.py) uses uniformly permuted positions of existing votes
per item independently. Each reply is obtained from a fresh disjoint group
of q votes, up to three groups. For s supporters every subset of s of 100
positions has mass 1 / C(100,s). For a reply pattern multiply one polynomial
per used group, with coefficient C(q,j) at degree j when j supporters give
that reply, zero otherwise. Multiply by (1+x) to the number of unused
positions. Coefficient s gives the count for this ordered path on the item.
Products over items and sums over all paths give exact integers. Every
path tree sums to the full mass. The two baseline error rates are also
checked via independent effective label distributions.

| Test votes per reply | Ordinary mismatch | Repeat every decision | Repeat critical only | More than one bad reply for selective repeat |
|---:|---:|---:|---:|---:|
| 1 | 50.62% | 42.49% | 44.70% | 47.87% |
| 5 | 37.24% | 27.18% | 29.29% | 31.17% |
| 15 | 24.40% | 15.13% | 16.57% | 17.49% |
| 33 | 15.53% | 5.85% | 7.03% | 7.36% |

Mismatch means at least one different comparison from the full vote rule
within a group. These are conditional probabilities averaged over the
176 test groups. They include the eight predetermined cases. Development
has 168 groups, ten predetermined. [votes.json](votes.json) stores each
cell as expected replies, probability of over one bad reply and mismatch
probability, with a common denominator within each block. Summaries cover
all blocks and active ones separately. Fresh votes do not satisfy the
single-fault promise in general. The proposed schedule loses on mismatch
to repeating every decision here.

## Numbered ballots

[ballot_review.py](../../src/reprocheck/ballot_review.py) handles the fixed
ballot record directly. Ballot IDs are one-based within an item. A vote
supports the old key or opposes it. Keep on a strict majority, apply on a
tie or minority. For discovery read each required item until one side
reaches its winning threshold t. With at most one bad reading the apparent
dispositions contain at most one bad item. Only critical items need
hardening. For each such item continue to t+1 winning votes or exhaustion.
At t+1 even one wrong reading leaves t. At exhaustion with exactly t
winning votes, reread those t ballots. A wrong losing vote could only
increase the winner's true support. On a conflict take a third reading,
recalculate the item and finish any remaining comparisons without further
protection. The proof allows arbitrary disagreement among voters.
It requires repeat access to the same, immutable numbered ballots.

With w votes for the winning side among 100, the expected first passage
to t in a uniform order is 101t/(w+1). By exchangeability, the 100−w other
votes occupy w+1 equal-mean gaps around the winners. The hardening cost
including discovery is 101(t+1)/(w+1) when w>t and 100+t otherwise.
[ballots.py](ballots.py) checks both by summing the exact position laws.
No claim of minimum ballot cost is made.

| Clean expected total readings | First majority | Double every read | Harden every item | Harden critical | Earlier tree + critical |
|---|---:|---:|---:|---:|---:|
| Test | 31,809.14 | 63,618.29 | 32,684.13 | 32,617.86 | 32,617.86 |
| Development | 28,849.72 | 57,699.44 | 30,110.72 | 30,089.20 | 29,947.07 |

The test saving of 0.203% against hardening every queried item misses the
exploratory 2% target. Protection adds 2.54% relative to ordinary counting.
On development the earlier discovery policy gives a lower ballot cost.
The units here are individual readings, not queries, seconds, people or
raw votes newly collected. The earlier policy optimized under a unit
question cost. Cheap questions and cheap individual readings need not
induce the same schedule.

For adversarial replay, assign each item s supporting slots from the first
s positions when sorting the numbers 1 through 100 by the digest of
`rc57/{tag}/{zero_based_block}/{zero_based_item}/{slot}`. This reproduces
the count, not an original voter order. Flip each possible clean-path reading
once in separate runs. All 32,585 test and 30,047 development faults
preserved every required comparison. Of these, 452 and 1,410 respectively
produced detected conflicts. The largest injected run lengths were 485 and
471. None of these runs measures a natural human fault rate.

## Independent transcript checks

[verify.py](verify.py) accepts three pinned panels and ignores query order.
For repeated binary decisions, the price of a proposed disposition is
the number of contradicting observations. For numbered votes, start with
all slots opposing, then add the cheapest j price differences to obtain
the minimum contradiction count for j supporters. Minimize separately over
the two majority regions. For each model pair use a dynamic program over
achievable score differences with these prices. Include even the minimum
price for decisions outside the current scope. The smallest price over
all decisions must be ≤1. The least price for a different sign in any
scope must exceed one for the ranking to be forced.

The CLI checks the specified acquisition sequence as well. A matching
report confirms computation, not the source of the observations. The
two-error demonstration is intentionally consistent with a different
underlying world under the one-fault promise. It passes conditional replay.

## Reproduce

Use Python 3.11 or newer. These standard-library commands work from the
repository root or the source folder of the full distribution.

```sh
python3 -I -S -B benchmarks/one_error/check.py
python3 -I -S -B benchmarks/one_error/votes.py
python3 -I -S -B benchmarks/one_error/ballots.py
```

Install the package for the next commands. Only the fetch step requires
network access when the source cache is empty.

```sh
python3 benchmarks/double_release/fetch.py /tmp/rc57-votes
python3 benchmarks/one_error/freeze.py
python3 benchmarks/one_error/counts.py /tmp/rc57-votes
python3 benchmarks/one_error/check.py --production
python3 benchmarks/one_error/votes.py --production
python3 benchmarks/one_error/ballots.py --production
```

See [the compact guide](README-RU.md) for the two interactive examples
and [the previous data record](../errata/README.md) for MMLU-ProX provenance.
The CLI accepts `--one-error` or `--ballots N` in `order-session`. The
former uses `--decide ID keep|apply` and the latter uses
`--decide ID:SLOT support|oppose` with 1 ≤ N ≤ 101. Use `--save` with a
new path and `--session` to resume. The earlier unprotected modes remain
available. The exact planner refuses more than 250,000 grouped states or
2,000,000 state-by-sign coordinates under the product bound. Histories
contain public answers. Keep private inputs and transcripts private.
