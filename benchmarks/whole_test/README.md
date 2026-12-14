# A single bounded message for a full paired test

Technical reproducibility record for 0.52.0. Consider two public binary
prediction columns on the same ordered rows. A positive message means the
absolute difference in hits is at least two. A refusal is inconclusive.
The receiver learns neither the direction nor the exact scores from the bit
alone, except when other information determines them. The public identifier
and profile must be fixed in advance. Issue one bit and keep the draw private.

## Verify locally

From the source root, use Python 3.11 or later for the standalone checker.

```sh
python3 -I -B -S benchmarks/whole_test/verify.py
```

It checks file digests, feasibility and matching rational upper bounds for 14
linear programs, all 96 scaled comparators, per-task score consistency,
guard decisions, comparisons and deletion curves. It checks archived AUC
summaries for consistency. The original-object replay below checks the raw
scores. The browser recomputes exact means, outcome probabilities and eight
feasibility bands. It does not solve an LP.

After installing ReproCheck, a toy run uses these commands.

```sh
reprocheck order-gap --panel examples/whole.json --whole-test main
reprocheck order-gap --panel examples/whole.json --whole-test main --release examples/whole-key.json > receipt.json
reprocheck order-gap --panel examples/whole.json --whole-test main --check receipt.json
```

The third command checks reachability only. It cannot authenticate the labels,
prove correct sampling or prevent repeated releases. The older pinned verifier
covers a different deterministic rule. The input supports up to 20,000 binary
pairs. Only one bit is covered, excluding timing, retries, selective publication,
auxiliary messages and other side channels.

## Assumption and object of protection

Among d disagreements let T count correct predictions by model A. Agreements
cancel and the absolute hit difference is g = |2T−d|. Fix the public table and
any target answer (including an agreement). Allow the observer to condition
on at most one other exact answer. For either possible target value and every
such context of positive probability assume that the conditional law of T is

```text
(1−ε) C + ε R,             ε = 1/100.
```

R is arbitrary on feasible counts. C is any mixture of components. Each
component fixes an integer offset H in [0,d−m] and adds m independent binary
variables with individual probabilities in [1/q, 1−1/q]. The weights, offset
and parameters can all change with the target and the known answer. A smaller
contamination can also be written this way. This is a restriction on the
conditional distribution after observation. One percent here is probability
mass in each conditional law. It is unrelated to the fraction of bad rows.

One sufficient example has a block of at least m+2 mutually independent
uncertain disagreement labels, independent of the remaining labels. The
remaining block can have arbitrary internal dependence. After fixing two
answers, condition on all but m remaining independent bits to construct the
mixture. Dependence through a latent class is possible when the same argument
works within every class. Independence of a hidden subset by itself need
not survive conditioning. In particular a known bit can encode its parity.

The settings (m,q) are main (16,6), smaller (12,6) and example (4,3).
With d < m+2 we choose silence by public convention. This conservative guard
is not an impossibility claim. The number of disagreements does not establish
the assumption. No test of the observer's actual knowledge is available in
TabRepo. The previous six-bit stress test is a useful check. Adding an
alternating perturbation of 1/324000000 changes each conditional mass by at
most a millionth in relative terms since every five-bit marginal is unchanged
and the smallest original atom is 1/324. After conditioning on at most two
bits, the product law has at least four independent bits left. Thus the
perturbed law fits the example setting. The refusal likelihood ratio in that
context changes from 394999917/315999926 under the previous rule to
215938451907/232383966671 under this one. No such conclusion is drawn about
the larger perturbation in the previous study.

## Finite program and exact guarantee

For each parity z = d mod 2 choose a profile p indexed by
min(8, floor(g/2)). Set p[0]=0 and constrain all other entries to [0,1].
Let M bound their maximum. For one latent component write j = floor(d/2)−H.
For s successes in its independent part the signed gap is 2(s−j)−z.
The expectation is affine in each of the m rates with the others fixed.
It suffices to check endpoint patterns. For h high rates the integer mass
at s is the coefficient of x^s in

```text
((q−1)+x)^(m−h) (1+(q−1)x)^h.
```

Divide by q^m and fold the masses onto the profile to get a probability
vector w. Reflection takes (j,h) to (m−j−z,m−h). At j ≤ −8−z the entire
support falls in the constant tail. Thus −8−z through floor((m−z)/2)
suffices and covers all table sizes at once. The separate checker sums
binomial coefficients and explicitly tests both reflections and two extra
shifts beyond each tail.

Maximize L subject to every row satisfying the following bounds.

```text
0 ≤ L ≤ (1−ε) w·p
(1−ε) w·p + ε M ≤ U ≤ 1
4U ≤ 5L
5U − 4L ≤ 1
```

Every admissible mixture lies in the common interval [L,U]. Two hypotheses
can have completely different mixtures. The last two inequalities compare
the worst two points in the interval for confirmation and for refusal. By
Bayes' rule the posterior odds divided by the observer's conditional prior
odds lie in [4/5,5/4] for either message of positive probability. Linear
inequalities also cover the always-silent case. The objective is a lower
bound over distributions, never a promised chance on each particular key.

The witnesses prove optimality for this shared envelope and eight-parameter
flat-tail family. The envelope may compare extremes that cannot coexist under
one joint law. No optimality over all mechanisms or all mutually consistent
priors follows. The exact integer simplex from the previous study produces
a feasible x and nonnegative dual y. For Ax ≤ b and x ≥ 0 the checker proves
Aᵀy ≥ c and b·y = c·x. Matching bounds certify the optimum without relying
on solver tolerances.

### Why a monotone rule can fail

A size-independent nondecreasing profile on one parity has a limiting value
M. A far enough shift approaches M. A central shift can put probability α
on the forbidden gap, so its lower endpoint with contamination cannot exceed
(1−ε)(1−α)M. Here α is the largest endpoint probability of the one central
count for even parity or the two central counts for odd parity. If
5(1−ε)(1−α) < 4, confirmation alone forces M = 0 under the common envelope.
This condition holds for both main parities. The stored direct comparator
also checks the refusal bound. Nonmonotone profiles can fill the dip near
the tie while keeping probabilities elsewhere below one.

### Breakdown under larger arbitrary mass

For the same family solve an auxiliary program without contamination or
odds constraints maximizing B = 5 min(w·p) − 4 max(w·p). If B > 0 any
maximizer has peak one by scaling. For a nonzero profile normalized to peak
one, the positive-message constraint at contamination e requires
(1−e)B ≥ 4e. Conversely if it holds for the maximizer, scaling the whole
profile down by a sufficiently small positive constant also satisfies the
refusal constraint. Thus the critical mass for a tunable table is B/(4+B).
If B = 0 this rules out every positive e. It need not exclude e = 0.
This is a threshold for reoptimization within the envelope. The published
main policy is certified at 1% only.

| Main profile | Guaranteed lower endpoint | Critical mass after retuning |
|---|---:|---:|
| Even | 68.835% | 12.711% |
| Odd | 43.630% | 5.867% |

### Reproducibility correction

The original local lock 87d35a4 is preserved in [locked_profiles.json](locked_profiles.json).
Its shift range began at −8 in both parities. For odd d the first gap at
that shift is 15, so the all-tail witness was missing. The independent
checker exposed an infeasible auxiliary lower bound in two odd cases.
The raw upper bound for the unscaled direct rule also needed the all-safe
shift. Commit e6bff72 includes the missing shifts. The auxiliary numbers
in the original lock are superseded. All six protected profiles including
their duals, all periodic comparisons and all applied direct scales are
identical. The independent checker enforces this against the lock. The
current CLI uses the corrected file and digest.

## Third-party experiment

The source is [TabRepo by Salinas and Erickson](https://arxiv.org/abs/2311.02971)
using the [2023-11-14 context](https://github.com/autogluon/tabarena/blob/3785b6f7a7853d992627cf97908081d54d908bd3/tabrepo/contexts/context_2023_11_14.py).
The previous study had used folds 0 and 1 and obtained the full public
performance table. Its code filtered those two folds. This is retrospective
follow-up on the same dataset families. No external registration, independent
time attestation, new human adjudication or blinded prospective test occurred.

* 4ae3149 fixed the [protocol](protocol.json), 43 datasets and endpoints before
  retrieving fold 2 prediction vectors or test label objects.
* 87d35a4 fixed the predictions and rules. The first pair lacks four
  KNeighbors configurations. There were no substitutions.
* 690167c fixed scoring. A module import collision prevented the initial
  scorer from starting. 4e61491 renamed the local assignment module and
  checked an identical forecast digest before the label requests.
* c8518d6 retained all outcomes. d4e74f4 added the exploratory competitor
  after observing them. All identifiers here refer to local Git history.

The reference suppresses residue classes modulo k containing the central
forbidden count or counts. Other classes share one scale. For raw endpoints
a,b use zero when 4b > 5a, otherwise min(1,1/(5b−4a)) for a nonempty
profile. Maximize the lower endpoint over periods 2 through 16, breaking
ties by smaller period. The main reference picked period 3 on both parities.

| Fold 2 | Tasks | Paired rows | Guarded | Period reference | New rule | Exploratory cycle |
|---|---:|---:|---:|---:|---:|---:|
| KNeighbors / CatBoost | 39 | 54,251 | 7 | 35.90% | 48.80% | 45.65% |
| RandomForest / LightGBM | 43 | 60,068 | 18 | 25.58% | 36.79% | 37.84% |

These are means of confirmation probabilities on the actual answer keys,
integrating over private randomness. Each task has equal weight, including
the guarded ones. The two pairs share rows. The 82 comparisons involve 43
datasets. No intersecting test row IDs were detected against available
prior folds for the same dataset. All 164 ROC AUC errors were reconstructed
within 3.06 × 10⁻¹⁶. Agreement checks alignment with the published metrics,
not the truth of the labels or the privacy model.

The primary targets were lower endpoints of 60% and 35%, plus at least
two percentage points over the period reference on each model pair.
Both passed. The first pair had 17 gains, 9 ties and 13 losses. The other
had 10 gains, 27 ties and 6 losses. Removing the six and five most favorable
tasks respectively suffices to miss the two-point target. This deletion
analysis is descriptive. It supplies no population confidence interval.

The extra comparator uses the same eight free probabilities folded onto
a cycle of period 17 or 18 in the win count, solving the same envelope
objective. It loses to the new rule on the first pair and wins by about
1.05 points on the second. This and the deletion analysis were added after
scoring. The smaller-core and example settings are descriptive only.
The example setting lost 0.27 points on the second pair.

## Original-object replay

Use the installed matching package, curl with range support and PyArrow
25 for the final comparison. The two cache directories must be distinct.
Missing objects are fetched. The original labels are kept outside the
package. The scripts compare against the locked artifacts by default.

```sh
B=benchmarks/whole_test
D=$(mktemp -d)
OLD=$(mktemp -d)
python "$B/inputs.py" "$D/public"
python "$B/design.py"
python "$B/assign.py" "$D/public"
python "$B/evaluate.py" "$D" "$OLD"
python "$B/alignment.py" "$D" "$OLD"
python "$B/challenge.py"
python -I -S -B "$B/verify.py"
```

Conditional odds are related to the [Pufferfish framework](https://proceedings.mlr.press/v151/ding22b/ding22b.pdf).
Relevant work on uncertainty in aggregates includes [noiseless privacy](https://www.microsoft.com/en-us/research/wp-content/uploads/2011/12/noiseless-asiacrypt11_lncs.pdf),
[dependent sums](https://cs.pwr.edu.pl/cichon/Opus5/KGR%2BMK.pdf) and
[coupled worlds](https://people.reed.edu/~agroce/FOCS2013.pdf).
Their assumptions and protected events differ. This record makes no
priority claim.
