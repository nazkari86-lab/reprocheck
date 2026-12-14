# How much evidence does an ordered top five require?

The 42 models answer the same questions. A reviewer knows how many questions
were excluded in each disjoint batch and can inspect all flags in selected
batches. What is the smallest disclosure that fixes the first five places?
Can the reader also tell whether a cheaper proof exists?

On this panel **836 flag rows in 34 batches suffice and are necessary**.
The optimum is unique. Using that proof alone, a reader can narrow its
minimum possible cost to **816–836**. Opening another **107** rows proves
optimality of the original proof. These numbers condition on the costs
and prior information below.

## What was measured

We reused the 42 target runs and 5,653 aligned questions from the
[answer-key audit](../key_audit/README.md) and the [review study](../review_risk/README.md).
[Stanford HELM MMLU](https://crfm.stanford.edu/2024/05/01/helm-mmlu.html) supplied
published results. [CAIS MMLU](https://huggingface.co/datasets/cais/mmlu/tree/c30699e8356da336a370243923dbaf21066bb9fe/all)
supplied question keys and subjects. The
[MMLU-Redux 2.0 annotations](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0/tree/372ea425445d51e1ba1188c56e5e893f8138621f)
by [Gema et al.](https://aclanthology.org/2025.naacl-long.262/) are
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We transformed
annotations into binary exclusions, counts and partial openings.
The narrow policy drops all 106 wrong_groundtruth rows, leaving 5,547.
A sensitivity drops all 368 flagged issues. No new model runs or human
annotations were commissioned. The data had already been inspected.

Rows are grouped by subject and original answer index, giving 228 batches
of 12 to 51 questions. We also group by subject alone. Opening a batch
reveals its complete exclusion vector and costs its size. The binary
score matrix, assignment to groups, policy and exclusion counts are
trusted inputs. The holder knows the flags before selecting evidence.
Only the reader has restricted access. Acquisition of the counts,
human labor, computation and bytes transmitted are outside the objective.
These are retrospective proof costs.

The [local protocol](protocol.json) predates the computation of the
prefix results, with the top five and the narrow fine grouping primary.
The [supplement](meta.json), [single-proof tie check](ties.plan.json)
and [shared optimum enumeration](optima.plan.json) are exploratory.
The registration record is local, without independent time certification.

## Results

Each entry gives the number of flag rows in a proof. Separate is the
union of individually cheapest proofs with fixed tie breaking. Greedy
selects the greatest total residual deficit covered per row. Minimum is
certified using all true flags. Reader is a lower bound reconstructed
from the minimum proof without the supplement.

| Grouping and exclusions | First places | Separate | Greedy | Minimum | Reader |
|---|---:|---:|---:|---:|---:|
| Subject × key, wrong key | 1 | 775 | 687 | 687 | 514 |
| Subject × key, wrong key | 5 | 971 | 836 | 836 | 816 |
| Subject × key, wrong key | 10 | 1000 | 836 | 836 | 817 |
| Subject × key, wrong key | 20 | 1077 | 1007 | 999 | 926 |
| Subject × key, wrong key | 42 | 1201 | 1201 | 1155 | 1107 |
| Subject × key, all issues | 1 | 2305 | 2082 | 2081 | 1509 |
| Subject × key, all issues | 5 | 2922 | 2640 | 2637 | 2397 |
| Subject × key, all issues | 10 | 2996 | 2713 | 2699 | 2582 |
| Subject × key, all issues | 20 | 3130 | 2928 | 2877 | 2682 |
| Subject × key, all issues | 42 | 3130 | 3058 | 3016 | 2921 |
| Subject, wrong key | 1 | 2385 | 2285 | 2285 | 1986 |
| Subject, wrong key | 5 | 2485 | 2485 | 2386 | 2185 |
| Subject, wrong key | 10 | 2485 | 2485 | 2386 | 2185 |
| Subject, wrong key | 20 | 2585 | 2585 | 2585 | 2485 |
| Subject, wrong key | 42 | 2685 | 2685 | 2685 | 2685 |

Greedy attained the minimum in 6 of 15 settings, including the primary.
The registered comparison saved 135 of 971 rows (13.9%). Four inequalities
initially need disclosure. There are 1, 1, 3 and 3 single-claim minimizers.
[Tie enumeration](ties.json) finds six unions of price 971 and three of
price 944. Even allowing perfect coordination among these cheapest proofs
leaves a saving of **108 of 944 rows (11.4%)**. This baseline restriction
matters. Allowing more expensive individual proofs in exchange for
overlap is precisely the joint problem. No saving occurred in two settings.

For the primary, strict directions follow from separate score intervals
for 744 of 861 pairs and from shared exclusions for 798 pairs. The other
two scenarios give 503 to 636 and 740 to 787. A separate adversarial
completion is allowed for each claim when testing whether all claims hold
universally. One batch realization must serve all claims when considering
the cost of a possible proof.

## Mathematics of the evidence

Order by retained hits. Include every tie at the cutoff. Express ties
by two weak inequalities to a representative. Compare consecutive tier
representatives strictly, and the last strictly against every outsider.
This is equivalent to the claimed ordered prefix by transitivity. The
primary has four neighboring comparisons and 37 checks against outsiders.

For claim j let d(j,i) be the first model's hit minus the second model's
hit on row i and t(j) the required margin, either 0 or 1. For batch b
with k exclusions let H(j,b) be the sum of its k largest differences.
The worst retained gap is L(j) = sum over i of d(j,i) minus sum over b
of H(j,b). This is attainable by disjointness. Revealing the actual
exclusions E(b) improves this floor by the nonnegative quantity
g(j,b) = H(j,b) minus the sum of d(j,i) over E(b). A proof must cover
every deficit D(j) = max(0, t(j) − L(j)). This gives a binary covering
problem with batch-size costs. For the top two the worst gap moves from
−38 to +1. The true gap is +5.

**Full-information certificate.** A feasible choice gives an upper bound.
For any nonnegative integer vector w, every proof must cover the weighted
sum of deficits. The exact one-dimensional minimum cost to reach this
sum is a lower bound. We may clip each gain to its residual demand.
Some branches fix a batch in or out and repeat on residual demands.
The lesser of the two branch bounds remains valid. [Integer replay](replay.py)
checks every split, bound and feasible set without trusting a solver.
[An additional DP](optima.py) traverses all equal-cost paths for the primary.
It removes branches whose remaining gains cannot meet a deficit. Exactly
one optimal batch set survives.

**Public certificate.** At disclosed batches use the actual gains. For an
unknown batch, the greatest possible weighted gain is the weighted sum
of H(j,b) minus the sum of the k smallest weighted row differences.
Sorting once after weighting respects common exclusions. Substituting
this upper bound into scalar covering gives a valid lower bound on
cost. The primary yields 653 for single claims, 782 for independently
maximized gains with the supplied weights, and 816 for shared gains.
These weights need only be valid. An independent implementation
[check_public.py](check_public.py) uses a Pareto frontier of gains and
costs. It imports no project code and accepts only the released case.

**Is 816 attainable?** [Vector DP](ambiguity.py) enumerates feasible
gain vectors within each unopened batch, then combines batches at most
once with residual demands capped at zero. It exhibits a hypothetical
completion under which 816 works. It holds fixed the opened flags and
the counts. The hash tree authenticates actual openings. The admissible
information model ignores hidden hashes as an oracle about hidden flags,
selection behavior and unpublished totals. The hypothetical completion
is not claimed to open the actual cryptographic commitment. The 816
figure is an information bound in that model.

**How expensive is proof of minimality?** Of the 47 batches with flags,
13 are still unresolved. The [supplement calculation](cost_audit.py)
considers all 8,192 subsets. Each of seven cheaper hypothetical proofs
defines a set of batches where it disagrees with the true flags. Any
successful supplement must hit each such set, or that alternative stays
possible. Checking all subsets rules out every price below 107. Batches
58, 73 and 119 (zero-based) cost 29, 27 and 51. At those actual openings,
the weighted bound reaches 836. [All eight partial views](stages.json)
are independently recomputed by vector DP. Alternative proofs pay for
every batch they use, even when the reader already knows that batch.

Thus the minimum disclosure for proving the order **and** establishing
the minimality of its included proof is 943 rows. This is one row below
944, which addresses the order alone. Comparing 943 to 944 does not
measure the saving for an identical task. The unique 836-row proof is
needed for the first part of the two-part requirement.

## Where this fits

[Kuboyama, 2026 preprint, §4.1](https://arxiv.org/html/2609.18622v1)
already formulates hindsight winner certification by covering multiple
rival deficits. We make no priority claim for that idea. Here the reader
knows fixed exclusion counts within batches, multiple ordered tiers are
required, and we study the separate cost of establishing that a given
disclosure is minimal. All 15 settings are related analyses of one panel.
Independent human replication, operational savings and external
generalization remain open.

## Replay

Run from the repository root or extracted source directory. The first
three checks use the Python 3.12 standard library and the included source.

```sh
python3 -B -S benchmarks/shared_order/replay.py
python3 -B -S benchmarks/shared_order/ties.py
python3 -B -S benchmarks/shared_order/optima.py
```

For full data replay follow [input acquisition](../key_audit/README.md#recompute)
and [review extraction](../review_risk/README.md#reproduce-the-evidence).
Use the same Python 3.12 environment with NumPy 2.5.2 and SciPy 1.18.0.

```sh
python benchmarks/shared_order/inputs.py --cache outputs/screen
python benchmarks/shared_order/cost_audit.py
python benchmarks/shared_order/stages.py
python benchmarks/shared_order/choose.py
```

The last command retries proposal generation with SciPy. Solver outcomes
can vary. Replay of stored proofs uses exact integers. To issue an example,
select two fresh folders. Fresh randomness changes the digest.

```sh
python benchmarks/shared_order/issue.py --public outputs/released --private outputs/holder
python3 -I -B -S benchmarks/shared_order/check_public.py --folder outputs/released --sha256 PIN
python3 -I -B -S benchmarks/shared_order/check_public.py --folder outputs/released --sha256 PIN --supplement outputs/released/order/audit.json
python3 -I -B -S benchmarks/shared_order/crosscheck.py --folder outputs/released --sha256 PIN --app /path/to/reprocheck
```

Replace PIN with the independently conveyed SHA-256 digest of anchor.json.
Do not share the holder folder for a partial-information demonstration.
The full research archive intentionally includes the complete transformed
flags in review_risk/fixture.json. The separate public ZIP omits that
fixture, the supplement, private plans and hidden nonces.

For another small example run the following with the installed CLI.

```sh
reprocheck order-share --scores examples/batches.csv --labels examples/batch-flags.csv --top 2 --policy remove --folder order
reprocheck order-verify --scores examples/batches.csv --folder order --sha256 PIN
```

The score CSV has item_id, batch, then 2–64 distinct binary model columns.
Use at most 10,000 rows and 256 batches. Supply matching item_id and
exclude columns privately. The default publisher uses greedy selection and
deletion of redundant batches. It does not promise optimality. A proposal
may supply sorted zero-based indices of lexicographically ordered batches
in open and integer vectors in weights. An extra plan uses extra and
weights. Add --audit to order-verify to include that supplement. A
positive unresolved field means the reader still has an open cost gap.
