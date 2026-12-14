# Conditional score-gap audit · 0.49.0

Technical documentation for the `order-gap` command, independent checker and
interactive reader. All classifications in this benchmark were published
by third parties. ReproCheck simulates what an evaluator could release.

## What changed

In 0.48.0 a tie bit and its complement-preserving transformations left every
single label fair under the uniform prior. Two disagreeing positions suffice
to show the limit. A tie means that each model is right once. Knowing which
model is right on the first position determines the second.

Even checking each pair's resistance to one known label separately can fail.
Take columns 0000, 1111, 1100, 0011. Ask whether the first two scores tie
and whether the last two tie. Either question alone leaves every remaining
bit ambiguous after one revelation. Together the answers no and yes leave
only 0000 and 1111. The small-key suite enumerates these fibers.

Run `python3 -I -S -B side.py` from this directory with the preceding
hit_ceiling directory present. This separate, retrospective check uses the
previous 940 panels. After grouping by the complete equality vector, the
feasible keys are closed under complementation. One label forces another
exactly when their XOR is fixed throughout that group. The checker tests
both equal and opposite assignments using per-pattern counts, including pairs
within the same pattern. At the earlier one-hit ceiling, 427 panels released
at least one pair. In 312 of those, on the archived output, there is a
choice of one known label that determines another. The largest number of
additional labels forced by a single revelation was four. The earlier zero-hit
rule gave 55 affected panels among 167 active panels. These are existence
counts for the most revealing choice of a known label, not frequencies for a
randomly selected label. The earlier promises did not include side knowledge.

## Single-message interface

Two public binary prediction columns are arranged as row strings. They can
have up to 20,000 rows and **32 disagreements**. Do not choose or change
the panel, the models, the information budget, or the question using the
private labels. The default claim is an absolute difference of at least two
hits. A positive report certifies that threshold under honest execution.
A negative report makes no claim. Both Boolean outcomes are observable.
Reachability checking cannot establish which outcome is true.

Example from the repository root, after installing ReproCheck:

```sh
reprocheck order-gap --panel examples/gap.json
reprocheck order-gap --panel examples/gap.json --release examples/gap-key.json > receipt.json
reprocheck order-gap --panel examples/gap.json --check receipt.json
```

Use exactly one release per panel. The planning report is public and does
not contain observed scores. The panel digest is over the exact input bytes.
A browser export can be checked with the same command using the downloaded
panel and receipt. A different serialization has a different digest. The
browser demonstration uses the default settings on custom input.

Options include `--known` (0 to 32), `--min-gap` (1 to 32) and `--factor`
(an integer or rational at least one, numerator and denominator up to six
digits each). The prior interval is fixed in code. All protected outputs are
checked for both likelihood directions. The direct comparator in the
planning report can violate the bound and is never the fallback policy.

## Exact contract

Write d for the number of disagreements and x_i for the indicator that the
first model is right at disagreement i. Scores differ by 2 sum(x_i) − d.
Agreeing predictions have no effect on this difference. Put G equal to its
absolute value. A public policy chooses a subset of the attainable G values
at least as large as the threshold. It returns one if G belongs to that set
and zero otherwise.

Conditional on the two public columns, allow every product distribution on
binary labels with each marginal in [1/3,2/3]. This interval is an engineering
assumption. The benchmark does not estimate or validate it. For any unknown
target bit, any assignment of at most s other labels, and either message,
let A and B be the message probabilities given target zero and one,
respectively, under the same known facts. Require A ≤ R B and B ≤ R A.
Impossible messages with A=B=0 are harmless. A one-sided zero violates every
finite bound. Bayes' rule bounds the posterior odds divided by the odds
before this message by [1/R,R]. In particular with initial probability 1/2
and R=5/4, the posterior is between 4/9 and 5/9. A factor of 1.25 is not a
25 percentage point bound on probability.

The protected object is one remaining truth bit. This is a conditional,
model-dependent likelihood-ratio constraint of the kind described in
[the Pufferfish framework, Definition 1](https://proceedings.mlr.press/v151/ding22b/ding22b.pdf).
See also [Miklau and Suciu on prior information, §5](https://homes.cs.washington.edu/~suciu/miklau_suciu_jcsspreprint.pdf)
and [auditing Boolean attributes](https://www.cs.bu.edu/faculty/gacs/courses/cs535/papers/AuditingBooleanAttrbiutes.pdf).
No general differential privacy or priority claim is made. Correlated beliefs,
other score releases, side information beyond the known bits and inferences
from picking the panel itself are outside the contract. A side-information
source selected using unseen answers can encode additional facts. This mode
does not additionally guarantee the 0.48 realized-hit limit.

### Why a gap without a direction

For d>0, take independent priors giving the first model probability 1/3 of
being correct at every disagreement. Every key then has positive mass. If
a message logically implied a win for that model, its conditional expected
number of hits there would exceed d/2. At least one marginal would exceed
1/2. Its odds would have increased by a factor greater than two. A message
certifying an exact tie would require a factor at least two by the same
argument. Interchanging the models gives the opposite direction. Therefore
with R=5/4 even a single such possible message is forbidden. This argument
does not require any previously known labels. A direction-free certificate
of sufficient separation avoids this obstruction.

### Solver and its verification

For a disagreement target it suffices to fix k=min(s,d−1) other disagreement
bits. The fewer-known cases are mixtures of these with weights independent
of the target. Conditioning on any agreeing positions also leaves the
calculation unchanged. For each message the two linear inequalities in A
and B are multiaffine in the remaining independent probabilities. Their
extrema on the box occur at vertices by successive one-variable interpolation.
Thus checking every boundary assignment suffices for the whole continuum.

With n=d−1−k free positions besides the target, let u of them have success
probability 2/3 and the others 1/3. The integer coefficients of

    (1 + 2z)^u (2 + z)^(n−u)

give the free hit-count masses with denominator 3^n. Add the number of known
ones and either target value, then group coefficients by G. The rank order
of coordinates is irrelevant. Complement symmetry exchanges the two target
values. Conditional on a chosen gap set, let a,b be the two selected integer
masses. With R=p/q both messages pass exactly when each of pa−qb and pb−qa
is between zero and (p−q)3^n inclusive.

The objective maximizes the probability of a certificate under fair labels.
A positive gap g has mass 2 binom(d,(d−g)/2) / 2^d. Up to 16 gaps give at
most 65,536 masks. The implementation caches half-mask sums and tests in
decreasing fair mass, then increasing numeric mask. The least significant
bit denotes the smallest eligible gap. The first feasible set is optimal
among deterministic rules depending only on the absolute gap. Multiple
such output states conclusively establishing the same threshold could
also be merged into one positive bit, with all other states merged into
the negative bit, preserving the linear inequalities. The scope does not
cover randomized releases or selection based on individual positions.

In the four-disagreement example with one known second-model hit, put the
other priors at 1/3 for the first model. A direct negative answer certifies
a tie with likelihoods 1/9 and 4/9 for the remaining target. Its odds factor
is four. Releasing only at gap two gives positive likelihoods 4/9 and 5/9.
The negative answer combines gap zero with gap four. Even the larger gap
must sometimes be skipped. The exact worst factor over all priors is 5/4.

## Verification commands

Run these commands inside this directory. The first uses only Python 3.11+
and the standard library. The other three use the installed package. The
download command checks the OpenML metadata against the registered task,
flow and setup IDs and the prediction bytes against inputs.json.

```sh
python3 -I -S -B verify.py
python3 acquire.py ./cache
python3 forecast.py ./cache
python3 score.py ./cache
```

The independent numerical implementation uses direct binomial coefficients,
all smaller numbers of known labels and both orientations. For 99 cases it
checks both message bounds, worst-case witnesses, safe baselines, the optimal
mask and all higher-priority competitors. It visits 589,818 policy masks and
rejects 5,213 that would beat the selected rules. Masks with lower objective
or losing tie breaks need no risk test. The checker also verifies the observed
aggregate counts, possible signed fold differences and published score sums.
It cannot authenticate original files by itself. Raw replay checks each file.
Both implementations were developed in the same AI-assisted project.

## External archive and evaluation

The [OpenML benchmark documentation](https://docs.openml.org/benchmark/)
describes [suite 99](https://www.openml.org/api/v1/json/study/99).
The 40 run IDs and selection are in protocol.json. No new classifiers were
trained. The 20 tasks use existing Weka REPTree and NaiveBayes predictions.
All row IDs, ordered fold membership, label sets and targets match. Overall
and ten per-fold accuracies per run were verified to 10^−6 absolute error.
The panel creation step uses only the prediction columns and public IDs.
The raw files also contain targets. These checkpoints establish local order
of operations, with no external timestamp or prospective human trial.

| Commit | State |
|---|---|
| 4367244 | Task IDs, runs, comparison rules and endpoint definitions before retrieval |
| eedc563 | ARFF hashes, public-panel digest, all rule tables and witnesses before scoring |
| 38a6f31 | Target alignment and observed results |

A panel partitions one original test fold using disagreement and agreement
positions separately, as defined in protocol.json. There are 346 panels
from 200 original folds, with 42,465 positions used once each. 140 folds
needed no subdivision. There is no single claim about a whole task or
aggregate leaderboard. Some tasks are related. No independence assumption
across tasks or repeated sampling claim is used.

The parity comparator indicates an above-threshold gap only when the
remainder of the first model's disagreement hits modulo two rules out every
smaller gap. The modular baseline considers all moduli from two through d,
selecting the safe policy with the highest fair probability. Any unsafe
comparator candidate is replaced by silence. Direct is a separate unrestricted
control. The thresholds below were set before scoring.

| One known label, R=5/4 | Certificates | Mean task coverage | Intact folds only |
|---|---:|---:|---:|
| Always abstain | 0 | 0% | 0 / 140 |
| Safe parity | 74 | 19.56% | 24 / 140 |
| Best safe modular | 243 | 63.55% | 79 / 140 |
| Exact subset | 249 | 65.66% | 83 / 140 |
| Direct without the bound | 294 | 77.70% | 100 / 140 |

All 249 positive messages are true. The direct policy fails the stated
limit on at least one possible context in 343 panels. This is not a count
of disclosures on the actual labels. The two registered coverage comparisons
passed. The exact policy exceeds parity by 46.10 percentage points and the
modular comparator by 2.10 points using unrounded means. The latter comparison
has five favorable tasks, fourteen tied tasks and one unfavorable task.
Fair design utility and actual utility differ. With zero, one and two known
answers the exact method issued 254, 249 and 240 positive messages in
separate simulations. They must not be published together.
