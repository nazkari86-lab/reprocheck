# What can a reader prove without the hidden exclusion labels?

The [previous study](../certificate_cost) computed the shortest disclosure for
each complete label vector. This follow-up gives the reader only the scores
and the opened flags of one such disclosure. It asks how small a proof could
be in **any world agreeing with those flags**. The reader can recheck all
decisions and still lack enough information to verify optimality.

## The question in nine rows

A alone solves eight items and B alone solves one. The eight A wins are
known to have been retained. For either status of the B win the two-sided
exact McNemar test rejects at .05. With the B win retained, the p-value is
5/128. With it excluded, the p-value is 1/128.

* If B's win was retained, the shortest proof needs all eight A wins.
  Seven allow a 7 to 1 completion with p = 9/128.
* If B's win was excluded, six A wins and the one exclusion suffice.
  Five A wins against none have p = 1/16. With six disclosures one could
  instead show six A wins, but the hidden B win could then count.

The same revealed values support two different minima, 7 and 8.
Commitments would differ in these two worlds. We use hidden hashes solely
for integrity and never extract extra evidence from them. The example
concerns the information in the disclosed values. It makes no claim about
impossibility for protocols with additional trusted aggregates or other
proof systems.

## Two costs and one public bound

Let P be disclosed flags sufficient to force the vector of binary test
decisions on the 158 selected pairs. Each row may be retained or excluded.
The score table and ordering of items and models are fixed. A proof Q
may use a different subset, including previously hidden rows. Its
assignments must agree with P on any overlap. Q must force the decisions
using Q alone. The reader does not get P as free additional evidence
when testing sufficiency of Q.

Write C(f) for the shortest proof for a fully specified truth f and
M(P) for the minimum C(f) over completions that agree with P. For the
actual truth f the following inequalities hold.

    weighted lower <= M(P) <= size of compatible hypothetical proof
    M(P) <= C(f) <= size of P

The hypothetical proof is an upper bound on M(P) only. It need not be
valid for the real labels. The [protocol](protocol.json) was saved at local
commit 0ed9be3 before computing these new bounds. All prior full-information
outcomes were already known. There is no new holdout. All four settings
use the same 10,000 images and votes. The two panels each have 80 systems.

| Panel and support | Greedy | Full minimum = size of P | Strongest single pair | Weighted lower | Primary gap P minus lower | Alternate proof | Remaining width for M(P) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5592 · 50% | 8,993 | 8,983 | 3,550 | 8,820 | 163 | 8,828 | 8 |
| 5592 · 80% | 9,045 | 9,026 | 3,455 | 8,809 | 217 | 8,819 | 10 |
| 4070 · 50% | 9,556 | 9,544 | 4,363 | 9,419 | 125 | 9,424 | 5 |
| 4070 · 80% | 9,526 | 9,505 | 3,975 | 9,347 | 158 | 9,354 | 7 |

In the primary setting one compatible proof removes 329 disclosures from P,
adds 35 hypothetical retentions and 139 hypothetical exclusions. The sum
8,983 − 329 + 35 + 139 = 8,828 is verified by [check.py](check.py)
using only the opened data, scores and [witness](results/5592-majority.json).
Thus 155 to 163 labels separate the actual minimum from the smallest minimum
consistent with P. The numerical uncertainty in the latter is eight labels.
The alternate proof must never be used to edit the underlying dataset.

## Why the checks work

For a pair let x and y be the counts of revealed retained A and B wins.
Let a and b be their largest possible counts, including unobserved wins.
All points of the integer rectangle [x,a] by [y,b] are possible since the
sides use disjoint items. Define need(y) as the smallest count of A wins
that rejects against y in A's direction. Define block(b) as the smallest
opposing count preventing b wins from rejecting. Both thresholds are
computed with exact integers. Impossible counts use n + 1.

* If x >= need(b), every completion rejects in A's direction. Use the
  reversed condition for B. Both directions cannot occur in an all-reject
  rectangle since that would include a tie.
* A nonrejection is forced exactly when a < need(y) and b < need(x).
  Otherwise some completion changes the binary decision.

Select the pairs with the fewest arbitrary exclusions needed to flip their
initial test. Break ties in input column order. The selected family
preserves individual tests at .05. It gives no family-wise error control,
sign inference on the population, or validation of the exclusion policy.

For any competing proof let u be retained wins on a specified side X,
and v excluded wins on the other side Y. Write B for all Y wins. For a
rejection in X's direction require u >= need(B − v). For nonrejection
require u >= block(B − v) to prevent Y winning and apply the same condition
in reverse. A competing proof compatible with P cannot keep an item already
known excluded or exclude one already known retained.

For each nonnegative pair of integer coefficients c,d compute the minimum
of c u + d v over these feasible counts. Multiply by a nonnegative integer
price w and sum all such inequalities. This total is necessary for every
proof. A row can contribute to several pairs but can have only one status.
Take the greater of its possible contributions as a retained and an
excluded row, respecting P. The sum of the k largest row capacities bounds
the most that k disclosures can supply. The smallest k reaching the target
is a valid lower bound. For a single nonrejected pair the two unit-cost
directions can be added, since a row cannot serve both in the same proof.

[optimize.py](optimize.py) proposes prices using a fractional covering
problem with separate variables for the two possible statuses of hidden
items and a sum cap of one. A solution from floating point is never trusted.
The verifier checks the integer inequalities from scratch. Dropping a
price can weaken a bound. The verifier reports equality only when the
bound matches the supplied disclosure count. The greedy issuer tries
lower incidence first and always rechecks sufficiency. No approximation
guarantee is assumed.

## Replay

Run from the repository root or the packaged source directory. The full
[earlier replay](../certificate_cost/README.md) verifies the previous
exact minima against the six pinned input files. Omit --fetch when those
files are already present. Use new output directories for each run.
The issuer generates fresh salts, so pins will differ. Stored plans are
independent of those salts. Python 3.12, NumPy 2.5.2 and SciPy 1.18.0
were used for the numerical steps.

```sh
python3 -B -I -S benchmarks/public_proof/example.py --out outputs/joint
python3 -B benchmarks/certificate_cost/replay.py --raw outputs/vision --fetch
python3 -B benchmarks/public_proof/issue.py --raw outputs/vision --out outputs/issued
python3 -B -I -S benchmarks/public_proof/study.py --issued outputs/issued
```

To check only the primary witness, give the verifier scores.csv, the
bundle directory and the candidate file. Convey the expected anchor
digest independently. The following command reads a local digest for
replay only. check.py uses the Python standard library and the packaged
source. It never reads raw votes, summaries, or the greedy disclosure.

```sh
case_dir=outputs/issued/5592-majority
pin=$(cat "$case_dir/bundle.sha256")
python3 -B -I -S benchmarks/public_proof/check.py \
  --scores "$case_dir/scores.csv" --folder "$case_dir/bundle" \
  --sha256 "$pin" --candidate benchmarks/public_proof/results/5592-majority.json
```

To generate weights for a new public disclosure, use the following
optional step. The reader accepts the resulting prices.json alongside
the original bundle. The CLI requires ReproCheck installed. The browser
accepts canonical files from this version, plain unquoted score CSV with
ASCII item IDs and files up to 16 MB each. Forged pin, changed flags or
a foreign weight file fail verification. Only share the public files
appropriate to the review. Do not combine separate disclosure bundles
if the two together would reveal more than intended.

```sh
python3 -B benchmarks/public_proof/optimize.py --scores "$case_dir/scores.csv" \
  --folder "$case_dir/bundle" --sha256 "$pin" --output "$case_dir/prices.json"
reprocheck review-verify --scores "$case_dir/scores.csv" \
  --folder "$case_dir/bundle" --sha256 "$pin" --weights "$case_dir/prices.json"
```

The exploratory search for shorter compatible proofs can also be repeated.
A different solver version may yield different prices and feasible sets.
Check candidates on their merits. The referenced results remain fixed.

```sh
python3 -B benchmarks/public_proof/alternative.py --issued outputs/issued --out outputs/candidates
python3 -B -I -S benchmarks/public_proof/study.py --issued outputs/issued \
  --candidates outputs/candidates --save outputs/recomputed.json
```

## Limits and provenance

The [DS3Lab predictions](https://github.com/DS3Lab/online-active-model-selection)
and [CIFAR-10H votes](https://github.com/jcpeterson/cifar-10h) come from
external research groups. The exclusion rules are ours and measure
disagreement with the published label. The prior [source reconciliation](../certificate_cost/README.md)
applies throughout. The data are public. Restricting the verifier's inputs
is a methodological experiment. No privacy or time savings have been
demonstrated. The hash binds the issuer's data after a trusted pin and
does not authenticate the initial labeling process.

Related work includes [The Query Complexity of Certification](https://arxiv.org/abs/2201.07736)
and [Certification with an NP Oracle](https://arxiv.org/abs/2211.02257).
We make no first-in-field claim. The implementation and analysis were
prepared with Codex. Separate GPT-6.1-sol checks examined the argument
and replayed the primary case with SciPy using four public files. That
replay found 80 rejections, 78 nonrejections and a bound of 8,820. No
independent human replication or contest assessment is implied.
