# Private randomization of a single score-gap decision

Technical record for ReproCheck 0.51.0. The input is a pair of public binary
prediction vectors on the same ordered examples. The key is private. A judge
may certify an absolute hit difference of at least two. A refusal leaves the
question open. There is no winner identifier in either message.

## Local replay

From the source root, run these checks with Python 3.11 or later.

```sh
python3 -I -S -B benchmarks/private_coin/verify.py
python3 -I -S -B benchmarks/private_coin/stress.py
```

The first checks eleven file digests, reconstructs the panel partitions,
audits the deterministic objective over 589,818 candidate masks, checks the
198 LP certificates and recomputes all seven comparisons from stored hit
counts. It checks the AUC summary for consistency. The second enumerates the
dependence examples below. Both run offline using only the standard library.
The browser uses BigInt to check the randomized bounds given the archived
incumbents, plus five exact macro averages per comparison. It rounds only
for display. It also enumerates the first dependence example.

After installing the package, inspect a public plan, or issue one experimental
message on the toy panel and check its format and reachability.

```sh
reprocheck order-gap --panel examples/gap.json --private-coin preserve
reprocheck order-gap --panel examples/gap.json --private-coin preserve --release examples/gap-key.json > receipt.json
reprocheck order-gap --panel examples/gap.json --private-coin preserve --check receipt.json
```

The default denominator is 3. Use `--prior-denominator 6` or
`--prior-denominator 10` to change the prior family. Choose a single rule
before opening labels. Avoid exposing the seed, draw, realized conditional
probability or multiple messages. A receipt alone cannot authenticate labels
or prove honest sampling. The previous pinned Rust/Wasm proof is limited to
the original deterministic policy. There is no retry prevention or operational
side-channel protection here.

## What the optimum means

Condition on the public predictions. Let d ≤ 32 count disagreements. On
each disagreement set the bit to one when the first model is correct.
At t such bits the absolute difference g equals |2t − d|. An agreement
affects neither the difference nor a gap rule.

The reader has an independent product prior on binary answers with each
probability in [1/q, 1 − 1/q]. They may know at most one other exact answer.
For each target and either message the posterior odds divided by the
conditional prior odds must stay in [4/5, 5/4]. Equivalently compare the
two message likelihoods given target zero and one in both directions.
An impossible message under both hypotheses passes the linear inequalities.
This is a conditional disclosure model for one bit. It has no guarantee for
arbitrary correlated priors, shared additional observations or joint releases.

The design objective is the probability of certifying a uniformly random key.
The evaluation objective uses the realized keys and averages over private
randomness. These two objectives can rank the same rules differently.

* The deterministic reference maximizes uniform coverage among subsets of
  the eligible absolute gaps at that q, breaking ties by smallest mask.
* The preserving randomized rule fixes probability one on every gap in
  that reference. Every old positive survives on every key by construction.
* The unrestricted randomized rule is free to sacrifice old positives.
  Both randomized rules require zero probability on gaps below two.

### Why an upper bound in gap coordinates applies to arbitrary private coins

A binary mechanism using independent private randomness is specified by one
confirmation probability per complete key. For any feasible mechanism average
those probabilities over agreement labels drawn independently and fairly.
For a disagreement target the resulting inequalities are original ones with
the agreement priors set to one half. A known agreement has no remaining
effect. An agreement target now has equal likelihoods. Truthfulness, required
positives and the uniform objective survive this step.

Now average over permutations of disagreement correctness bits and simultaneous
complement of those bits. Each transformation maps the entire prior box,
targets and possible known-bit contexts onto themselves. Truthfulness and
mandatory positives are invariant. The inequalities are linear in the
channel and the uniform objective is unchanged. Two disagreement keys lie
in the same orbit exactly when their absolute gaps agree. Thus an optimum
of the reduced LP attains the full randomized optimum for this objective.
This argument does not establish a deterministic optimum beyond the gap
family. A zero unrestricted optimum forces silence on every key, since
uniform probability is strictly positive for every key and every channel
probability is nonnegative.

### Exact constraints

A likelihood inequality is affine in each remaining prior separately.
Its extremes over a box occur at corners. When an extra known bit is
available, mixing the two inequalities for its values gives the inequality
without that bit because it is independent of the target. The reference
verifier checks both cardinalities explicitly. There are no disagreement
targets for d = 0. For d = 1 there is no other disagreement to reveal.

Fix k = min(1,d−1) for d ≥ 1. Let j be the number of known bits favoring
the first model, n = d−k−1, and h the number of remaining high priors. The
coefficient of z^s in

```text
((q−1) + z)^(n−h) (1 + (q−1)z)^h
```

is the mass at s successes scaled by q^n. Fold these masses onto the gaps
|2(j+s)−d| and |2(j+s+1)−d| respectively to form coefficient rows a and b.
For channel p put A = a·p, B = b·p. Enforce both double inequalities

```text
0 ≤ 5A − 4B ≤ q^n
0 ≤ 5B − 4A ≤ q^n
```

The upper bounds enforce the refusal constraints. Each eligible gap carries
weight 2 binom(d,(d−g)/2). After fixed columns are eliminated, maximize
w·x with Mx ≤ r, x ≥ 0, including x ≤ 1 in M. The simplex implementation
uses integer pivots with a common denominator and Bland ordering. Each
stored witness y is nonnegative and satisfies Mᵀy ≥ w and r·y = w·x.
Weak duality gives the upper bound without trusting the solver. Restore
fixed weights and divide by 2^d for the uniform certification probability.
The dual entries identify a known sum, endpoint count, direction and side,
or a unit upper bound on a gap. The separate verifier expands binomial sums
and checks the witnesses using integer arithmetic and fractions.

At d = 6 and q = 3 the deterministic gaps are 2 and 6. With those fixed, the
remaining chance p at gap 4 obeys 45 + 92p ≤ 81 from the refusal constraint
with one known zero and four low priors. The optimum p = 9/23 attains all
constraints. The preserving and unrestricted uniform utilities are 211/368
and 367/592. Publishing a successful draw below 9 on the 23-point grid
would condition the first rule into a direct threshold rule which fails
the bound. Archive draws are for public simulations only.

## Where the assumption breaks

This is a post-study mathematical diagnostic, separate from the registered
empirical endpoints. Consider the same six-bit preserving rule. Give the
first two bits fair priors, and each of the other four a prior of one third.
Write b(x) for the product mass and form

```text
Pδ(x) = b(x) + (−1)^sum(x) δ,       0 < δ < 1/324.
```

The mass is positive and normalized. Summing out any bit cancels the
perturbation, so every five-bit marginal still equals its independent product
law. Total variation from b is 32δ. Given first bit zero, the chances of a
positive message for second bit zero and one respectively are

```text
A = 1231/1863 + 592δ/23
B = 1073/1863 + 664δ/23
5A − 4B = 1 + 304δ/23.
```

Here A and B are unscaled probabilities. The refusal likelihood ratio
(1−B)/(1−A) exceeds 5/4 for every such δ. Consequently this saturated
rule has no positive tolerance to arbitrary dependence around this product
prior, even with all five-bit marginals unchanged. At δ = 1/648 the ratio
is 707/558. The size of the violation shrinks to zero with δ.

A separate example chooses the first bit fairly and independently, and
the last five uniformly among the even-parity vectors. All four-bit
marginals are uniform. Without knowing any answer in advance the chances
of confirmation conditional on the first bit are 1 and 27/184, so a
refusal reveals that bit. Neither construction estimates how often these
dependencies occur in a particular dataset.

## Public inputs and order of operations

The source is [TabRepo](https://github.com/autogluon/tabarena/blob/main/tabrepo.md)
by David Salinas and Nick Erickson, [AutoML 2024 paper](https://arxiv.org/abs/2311.02971).
The [context](https://github.com/autogluon/tabarena/blob/3785b6f7a7853d992627cf97908081d54d908bd3/tabrepo/contexts/context_2023_11_14.py)
uses the archive from 2023-11-14. See [selection](protocol.json) and
[follow-up](followup.json) for exact identifiers, exclusions and targets.

Local Git history records the order of this reconstruction. It provides no
external timestamp, blinded human adjudication or proof that the public data
were previously unseen by others.

| Step | Local commit | Record |
|---|---|---|
| Selection before requesting selected predictions and labels | 7ae234a | 43 binary tasks, 2,900 to 50,000 rows, exclusions in protocol |
| Fold 0 prediction hashes | 8169523 | Four missing KNeighbors configurations retained without substitution |
| Forecast before requesting test labels | 7a8d5dc | 39 tasks, panel and rule hashes, one public simulation |
| Scoring and first outcomes | 6eb87e1, 99cb33d | Separate label objects, aggregate hits |
| Follow-up after the first outcomes | fef0bf3 | Second fold, broader priors, two model pairs |
| Follow-up forecast before its label requests | 206670b | Rules and panel hashes for both pairs |
| Follow-up scoring and outcomes | e06e984, 0d4ba72 | Includes the missed joint target |
| Cross-checks after scoring | 008ea2d | AUC alignment and exact bounds |

Threshold stored probabilities at 0.5 with ties going to one. Order by
SHA-256 of the specified dataset name and row position, take groups of 64
and recursively halve groups with more than 32 disagreements. Keep every
row, including trailing panels. Each dataset gets equal weight after
averaging over its own panels. Model suffixes are `_c1_BAG_L1`.

| Pair | Fold | q | Tasks | Rows | Panels | Deterministic | Preserve | Unrestricted | Forced silent |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| KNeighbors / CatBoost | 0 | 3 | 39 | 54,264 | 869 | 44.066% | 46.258% | 37.511% | 249 |
| KNeighbors / CatBoost | 1 | 3 | 39 | 54,261 | 868 | 44.181% | 46.700% | 40.629% | 251 |
| KNeighbors / CatBoost | 1 | 6 | 39 | 54,261 | 868 | 28.195% | 31.739% | 28.563% | 481 |
| KNeighbors / CatBoost | 1 | 10 | 39 | 54,261 | 868 | 14.094% | 17.929% | 19.507% | 653 |
| RandomForest / LightGBM | 1 | 3 | 43 | 60,078 | 957 | 9.513% | 9.805% | 8.781% | 798 |
| RandomForest / LightGBM | 1 | 6 | 43 | 60,078 | 957 | 1.952% | 2.420% | 2.691% | 938 |
| RandomForest / LightGBM | 1 | 10 | 43 | 60,078 | 957 | 0.664% | 0.664% | 0.618% | 954 |

The primary target of +1 percentage point passed with +2.192 points.
Nineteen tasks gained and twenty tied. Counts pooled across panels were
421 deterministic, 444.982 expected preserving and 449 in the single
frozen simulation. The macro fair objective favored unrestricted over
preserving (40.899% versus 40.150%). The realized-key comparison reversed
that order. The reversal repeated on both pairs at q = 3.

KNeighbors was correct in 1,451 of 8,610 fold 0 disagreements. Of the
37 tasks with disagreements, 31 had a rate outside [1/3, 2/3]. This
diagnostic motivated the follow-up. Such a rate does not identify any
individual reader's prior. Broadening its allowed range cannot repair
arbitrary dependence.

The joint follow-up target was +1 point for each pair at q = 6. Gains were
+3.544 and +0.468 points, so it failed. At that width every d from 0 through
7, plus 9 and 11, has unrestricted optimum zero. Of the 938 forced-silent
panels in the second pair, 279 had a realized gap of at least two. The same
rows recur across q settings and the two pairs share fold 1 rows. No
overlapping test row IDs were found across folds on the 39 shared datasets.
Tasks, training data and model runs need not be statistically independent.
These descriptive differences do not supply a population effect or a claim
of operational privacy.

## Rebuild from the external objects

Use an installed matching ReproCheck, curl with byte-range support and a
writable cache. The scripts fetch missing objects and check them against the
locked records. Run from the source root. No registration flag is needed.
PyArrow is required for metrics.py and SciPy with NumPy for full_keys.py.
The local check used Python 3.12, PyArrow 25.0.0, SciPy 1.18.0 and NumPy 2.5.2.

```sh
B=benchmarks/private_coin
D=$(mktemp -d)
python "$B/predictions.py" "$D/public"
python "$B/forecast.py" "$D/public"
python "$B/outcomes.py" "$D/public" "$D/truth"
python "$B/holdout.py" "$D/public1"
python "$B/holdout.py" "$D/public1" --forecast
python "$B/score_followup.py" "$D/public1" "$D/truth" "$D/truth1"
python "$B/metrics.py" "$D"
python "$B/full_keys.py"
```

The last two programs reconstruct all 242 published ROC AUC errors from
raw probabilities and labels (maximum absolute difference 3.09 × 10⁻¹⁶),
and solve four small unrestricted-coordinate LPs numerically for d = 6,7
at q = 3 with both policies. The latter check is numerical. The upper
bounds in verify.py are exact. No raw label archives are included here.

## Related methods and scope

Conditional likelihood ratios have precedent in
[Pufferfish privacy](https://proceedings.mlr.press/v151/ding22b/ding22b.pdf).
Optimization over prior families also appears in
[robust local privacy](https://www.mdpi.com/1099-4300/26/3/233).
[Extremal mechanisms](https://jmlr.org/papers/v17/15-135.html) and
[symmetrization for local randomizers](https://proceedings.mlr.press/v162/asi22b.html)
give precedents for linear optimization and symmetry. The concrete objects
evaluated here are the truthful score-gap channel, pointwise retention
of previous confirmations, exact witnesses, dependence diagnostics and
the separate prediction and outcome replay. No priority claim is made.
