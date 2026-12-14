# Replaying the hit ceiling in ReproCheck 0.48.0

This is a software verification record. The public inputs are binary model
responses in a fixed order. The unknown variable is a binary key. The output
is one clipped ranking, including its length, or one vector of equality bits.
The same panel must never be released twice under these independent checks.
A receipt checker only tests whether the selected rule can produce that receipt.

## Audit contract

For a fixed panel let h(a,y) count agreements of guesses a with key y.
Use independent labels, with P(Y_i=b) proportional to one plus the number
of classifiers choosing b. The optional second observer uses independent
fair labels. Each chooses a marginal mode on each row, once before release
and again conditional on the complete transcript. A deterministic tie
choice may differ by row. Use the same choice when a row ties both times.
For each transcript t check

    max over y giving t, and over tie choices, of
    h(posterior action for t, y) − h(prior action, y) ≤ K.

Every row must also have both labels possible after every output. The
optional half floor remains a separate condition under both priors.
Apply the inequality separately to each selected observer. Only the
action selection depends on the observer's prior. Every possible key is
covered, even one drawn from a different population. A different decision
rule, extra information, dependence used by the observer, or another
release can invalidate the calculation. It places no bound on calibrated
confidence, joint guessing, arbitrary gain functions, or total correct hits.
The worst tie choice is a mathematical envelope, not a prediction of one
reader's behavior. The sample labels in this folder are already public.

Context for implementers includes [pointwise maximal leakage, Example 2](https://arxiv.org/pdf/2205.04935)
and [strategy-based vulnerability, section IV](https://arxiv.org/pdf/2510.20922).
The first considers correct membership guesses in expectation, while the
second distinguishes beliefs used to act from the baseline used to evaluate.
Here each compatible key is scored separately, with a fixed observer and
an additive count. The literature check establishes no priority.

## Exact computation

Complement a prediction row and its target together when model 0 predicts 1.
There are at most seven nonconstant patterns for four models. For a pattern
with c rows and t target ones, its contribution to each model's hit difference
from model 0 is either zero or 2t−c. Permutation within the group preserves
all rankings and both working priors. Unanimous rows do not affect rankings
and retain their prior. ReproCheck builds exact marginal masses using the
existing rank counter, then enumerates the product of c+1 choices for the
active patterns to maximize the realized hit difference. No simulated keys
or floating point comparisons enter the bound.

Let d be the change in sign of twice the marginal probability of one minus
one. Each sign is −1, 0, or 1. The following per-pattern maximum is attainable
for each fixed key by choosing the eligible tie on every affected row.

| d | −2 | −1 | 0 | 1 | 2 |
|---|---:|---:|---:|---:|---:|
| Maximum extra hits | c−2t | c−t | 0 | t | 2t−c |

A strict switch from zero to one gains a hit on each one and loses one on
each zero. With one tied endpoint, losses can be avoided. Maximize the sum
over the histograms that actually produce the transcript. Maximizing each
pattern separately over different keys would give an invalid witness.

## Why the sibling algorithm changed

A child can be swallowed whole at the parent, or sent into its own subtree.
Every infeasible subtree must be swallowed. A feasible child can be swallowed
at a cost equal to its optimized vote-weighted pair count less what it earns
at the parent. Each cost is nonnegative. Try all extra subsets that could
improve on the incumbent. Recheck the entire combined stop group. Keep the
least cost, then fewer hidden children, then the lexicographically first
set. All decisions depend on public forecasts. This recurrence by induction
on remaining depth optimizes the stated utility within the whole-child
class. The maximum need not hold across policies that split a child.

Crucially, failure at a prefix cannot prune its refinements. For 0011 × 3,
0110 × 2, 0111 × 2, 0101 and 0100 the depth-two prefix (0,0,2,2) has 43
keys and worst gain 9. Its only two extensions have 15 and 28 keys with
worst gains 8 and 7. Every group passes support. At K=8 refining is feasible
and stopping is infeasible. The test suite checks all 512 keys directly.

## A limit on disclosing a strict winner

Assume no fixed score offsets and the uniform observer. Suppose a transcript
certifies that A beats B by at least g hits, for an integer g ≥ 1. On rows
where they disagree orient signs toward A. Let μ_i denote the conditional
mean of the signed true label, using either orientation for the remaining
rows. The sum of μ_i on disagreement rows is at least g. Both labels remain
possible on every row, hence |μ_i| < 1 and the total number r of nonzero
biases exceeds g.

On any key, maximize over prior tie choices. Each biased row where the
posterior mode is correct can contribute one hit. Every other row can
contribute zero. Averaging this maximum over the conditional uniform keys
gives (r + Σ |μ_i|)/2 > g. Some compatible key must therefore allow at least
**g + 1** extra hits. The proof applies to any single transcript that
certifies such a margin, including one that only implies the winner. A
predetermined single choice for all prior ties does not give this bound.

The bound is sharp. Let A and B disagree on g+2 rows. Report which side
won only at absolute margin g. Otherwise group the remaining keys into
one output. At either named outcome exactly one row favors the losing
side. Every label is ambiguous and the winning side's guesses get g+1
correct on every key. The remaining group is closed under complementation.
Tests enumerate g from 1 through 7.

Thus for the joint rule at K=1 explicit new ranking comparisons can only
be ties. A publication that depends solely on score equalities is invariant
under complementing the entire key. Each compatible key has its complement
in the same group and the uniform posterior stays fair on every row.
Its coupled gain is zero. The vote observer still requires a joint check.

The exploratory `--ties-only` mode removes pairs whose tie status is already
known, then checks every candidate subset in descending size and lexicographic
order until all possible joint answers pass. There are at most 64 subsets.
The question list is fixed before accessing the actual labels. The optimizer
maximizes the number of named pairs within fixed subsets. Some distinct
pairs induce the same equality predicate. One certified inequality gives no
direction, so equality counts and directed prefix utility are separate metrics.

## Reproduction

With Python 3.11+ from this directory, the independent checker needs only
the standard library.

```sh
python3 -I -S -B verify.py
```

It reads normalized per-pattern frequencies, reconstructs the 9,144 orders,
weights every histogram by binomial multiplicities, enumerates both tie
choices and independently reconstructs each optimal policy. It checks
per-order routing, all outcomes of the equality queries and the recorded
task and aggregate metrics. The two implementations share the aggregate
format and arithmetic in aggregate.py. This check cannot authenticate the
archive or the original row matching. No independent human audit is claimed.

With ReproCheck installed, run these from the same directory. The first
command fetches the registered archive members when absent. A copy of the
sibling adaptive_prefix folder is needed for the pinned archive reader.

```sh
python3 source.py ./local-cache
python3 freeze.py ./local-cache
python3 both.py ./local-cache
python3 measure.py ./local-cache
python3 equality.py ./local-cache
```

The source is the [HIVE-COTE 2.0 univariate prediction archive](https://www.timeseriesclassification.com/HC2.php)
and [UCR task metadata](https://cs.ucr.edu/~eamonn/time_series_data_2018/).
See protocol.json for selection, projection, sizes and exclusions.
The 88 files passed SHA-256, row counts, matching ordered labels and original
multiclass accuracy checks. The classifier files lack stable row IDs.
Permutations within the same class may remain undetectable. Public CSVs
include targets. Forecast code parses predictions and commits the decisions
before scoring. This establishes local ordering only.

| Local checkpoint | Meaning |
|---|---|
| e4b2ea1 | Primary protocol before retrieving the 88 prediction files |
| dd2e1ae | Seven routes and their mass and risk digests before scoring |
| c4b2381 | Additional dual-observer route after seeing the toy sensitivity, before scoring |
| 0144179 | Scored results and independent replay |
| ce36e34 | Post-outcome equality extension and sharpness tests |

## Observed checks

22 tasks, 29,782 rows, 940 disjoint panels of up to 32 rows from one
historical archive. No independent sampling assumption. Coverage first
averages panel fractions within each task, then weights tasks equally.
Gain uses half credit at ties, summed across panels. The last two columns
give the largest increase within any one panel under the vote observer,
maximized over tie choices.

| Rule | Pair coverage | Aggregate gain | Maximum on archived keys | Maximum over all keys |
|---|---:|---:|---:|---:|
| Silence | 0% | 0 | 0 | 0 |
| Full | 100% | 516.5 | 6 | 26 |
| 0.47 support-only pooling | 42.51% | 176 | 6 | 26 |
| Fixed depth, K=1 | 23.99% | 0 | 0 | 0 |
| Vote K=0 | 24.30% | 0 | 0 | 0 |
| Vote K=1 | 25.25% | 3.5 | 1 | 1 |
| Vote K=2 | 25.86% | 23 | 2 | 2 |
| Both K=1 | 24.79% | 1.5 | 1 | 1 |

At K=1 support and the vote ceiling pass in every panel. Old pooling can
exceed this cap in 441 panels, including 131 on observed keys under favorable
tie choices. The macro difference from the fixed rule is +1.25 percentage
points, below the 5-point target. Retention exceeds the separate 50% target.
The aggregate vote gain of 3.5 spans −27 to +34 under allowed tie choices.
Under uniform MAP the vote-only policy can exceed one extra hit in 51
panels (35 on observed keys), reaching 12 in the worst case. The dual
policy enforces both limits on every output.

Post-hoc utility audit counts only comparisons of nonidentical prediction
columns. Opposite directions are then both initially possible. The fixed
rule exposes zero such pairs. The vote rule exposes 87 of 3,469 and the
dual rule 34, all ties under the latter. In 178 panels every model made
the same predictions. The original headline coverage counts public ties.

The exploratory equality policy can answer 745 of 1,390 nonconstant pair
questions at K=1 on 427 panels. 246 are ties and 499 are undirected
inequalities. Collapsing identical question predicates within panels gives
599 of 1,098 distinct questions. K=0 permits 199 named pairs (183 distinct)
on 167 panels. These results reuse the same outcomes and are not an
independent replication of the extension.
