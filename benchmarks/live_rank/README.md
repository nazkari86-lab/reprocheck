# When can a reviewer stop checking a leaderboard?

An evaluator has a binary question-by-model score matrix. Some questions
might have to be removed for every model. The evaluator can inspect one
keep/drop decision at a time. They do not know how many removals there are.
We ask when the entire ordered top five, including ties, is logically fixed.

On two sets of model columns from HELM Lite, the proposed policy stopped after
**368 and 131 of 1,000 decisions**. A reader could reproduce the two
rankings using **348 and 123** of those decisions, respectively. The last
step has a concrete counterexample in each case. A replay on existing
labels does not measure the time or accuracy of a human review.

## Data lineage and registered scope

* [Stanford HELM Lite](https://crfm.stanford.edu/2023/12/19/helm-lite.html)
  provided the original binary final_number_exact_match values. All 94
  catalogued GSM8K runs in versions v1.0.0 through v1.13.0 were included.
  Cohort A is the initial release (31 runs). Cohort B pools the 63 later
  runs. Release settings such as stop=none are retained in [the catalog](catalog.json).
* [OpenAI GSM8K](https://huggingface.co/datasets/openai/gsm8k/tree/740312add88f781978c0658806c59bc2815b9866/main)
  supplies 1,319 unique test problems. The original zero-based row index
  gives the item_id in the exported tables. We matched exact question text
  and checked HELM's numerical id minus 7,473 independently. Every run
  contained the same 1,000 test questions with one prediction each.
* [GSM8K-Platinum](https://huggingface.co/datasets/madrylab/gsm8k-platinum/tree/e762492455a1cf7967de89f05b6bef72fc713b66/main)
  supplies 1,209 unique retained questions. The [authors describe their
  filtering](https://gradientscience.org/gsm8k-platinum/) using model
  disagreement and targeted manual review. The procedures did not review
  every question by hand. Our exact join found 110 absent items and 10
  revised answers across the full test. In the 1,000-question intersection
  there were 84 absent and six revised items. The primary policy drops
  both, leaving 910. A sensitivity drops only the 84 and still uses
  original scores. We never score old responses against a replacement key.
  The exported data contain decision flags and hit indicators, no answer text.
* [Local protocol](protocol.json), commit e741d85, was saved before the
  full download, evaluation or choice of any ranking policy result. We
  had seen file metadata, annotation counts, one run's schema, one example
  and its index alignment. Earlier work used other GSM8K and HELM files.
  There is no externally timestamped registration. The two cohorts have
  distinct model IDs and share all questions and curation labels. The
  [order stress test](sensitivity.plan.json) and [compression analysis](trim.plan.json)
  were planned after primary results were known.

In cohort B, Llama 3.3 70B had 942 and DeepSeek V3 had 940 hits on the
1,000 original questions. On the retained 910 the counts were 885 and
886. DeepSeek V3 joined two other runs in a tie covering places 3–5.
In cohort A, two distinct Claude identifiers shared fifth place. That
prefix contains six systems.

## Exact stopping rule

Let S be the known decisions. Keep every unknown row for a provisional
ranking. All comparisons use hit counts, so even dropping all questions
has a defined all-zero tie. For an oriented comparison A versus B write
h for its provisional gap and p for the number of unseen rows with
A correct and B incorrect. Only removal of one of these p rows can reduce
the gap. The exact minimum is **h − p**. Drop just those p rows and
keep the other unknowns to attain it.

Use the smallest model index to represent each provisional tie. Check
each tie member against its representative in both directions at threshold
t = 0. Check consecutive representatives and the last representative
against every outsider at t = 1. All these inequalities imply the entire
requested prefix by transitivity. Failure of even one gives two compatible
rankings. The provisional all-kept completion itself is feasible, so
there is no other uniquely guaranteed prefix. This is a necessary and
sufficient stopping rule. Its validity is independent of the query policy.

For each failing comparison, give every unseen positive row a vote of
1 + floor(1000 / (1 + h − t)). Open the highest total, breaking ties
by original row order. The factor 1,000 is a fixed heuristic. We make no
claim of optimal query selection. Equal uses a unit vote. Static follows
the proposed policy's all-kept schedule and falls back to adaptive choice
if the schedule runs out. Spread orders rows by the number of disagreeing
model pairs. Random reports the median over 32 seeded permutations.
Every baseline stops at the first guaranteed prefix.

## All results in number of inspected or disclosed rows

| Cohort | Policy | k | Pivot | Equal | Static | Spread | Random | Subset | Oracle |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | unchanged | 1 | 32 | 32 | 33 | 395 | 228 | 26 | 25 |
| A | unchanged | 5 | 368 | 393 | 414 | 977 | 997 | 348 | 346 |
| A | unchanged | 10 | 654 | 640 | 659 | 977 | 997 | 610 | 598 |
| A | present | 1 | 32 | 32 | 33 | 395 | 229 | 26 | 25 |
| A | present | 5 | 368 | 393 | 414 | 977 | 997 | 348 | 346 |
| A | present | 10 | 653 | 640 | 659 | 977 | 997 | 610 | 598 |
| B | unchanged | 1 | 87 | 99 | 88 | 273 | 661 | 67 | 40 |
| B | unchanged | 5 | 131 | 154 | 159 | 634 | 995.5 | 123 | 122 |
| B | unchanged | 10 | 229 | 232 | 241 | 634 | 996 | 217 | 217 |
| B | present | 1 | 87 | 99 | 88 | 273 | 661 | 67 | 40 |
| B | present | 5 | 131 | 154 | 159 | 634 | 995.5 | 123 | 122 |
| B | present | 10 | 227 | 232 | 240 | 634 | 996 | 219 | 216 |

The prespecified top-five comparison favored pivot against both equal
and static in both cohorts. The cheaper of those baselines needed 25 more
rows in A and 23 more in B. The first cohort's top ten went the other
way, with equal saving 14 rows under the primary policy. For the winner
in B the online method opened 87 rows even though a holder with access
to all labels could certify that claim with 40 rows.

**Subset** is the smallest disclosure using only decisions already
requested by pivot. **Oracle** is the smallest disclosure if all labels
are known in advance. Both require readers to consider any disposition
of undisclosed rows. For either calculation and one final comparison
the initial worst gap is minus the number of rows where B alone won.
A disclosed retained A win or an excluded B win increases that floor
by one. Select a common subset to satisfy all deficits at minimum cost.
The observed-only optimizer zeroes gains outside the collected trace.
For a lower bound multiply the deficits by nonnegative integer prices.
If even the largest r weighted row gains fall short of the weighted
demand, any proof costs at least r+1. In cohort B, 122 of the queried
rows can supply at most 247 against a target of 248. A feasible set of
123 closes the gap. Each of the 24 reported minima has an integer check.
No solver success flag is used as a proof.

**Order sensitivity.** An independent implementation initially used
additional logically redundant comparisons for ties. This preserved
validity and changed the requests. Under the specified convention all
eight primary path hashes matched. We then varied both model priority
and row order. Over 32 deterministic shuffles the primary pivot count
ranged from 365–384 in A and 131–137 in B. It beat each of the other two
active baselines on all paired shuffles. Columns 9 and 10 in A have
identical hit vectors. Collapsing them changes the target to distinct
columns. The same comparison still favored pivot in all 32 shuffles.
This does not establish identical model weights or outputs. The later
cohort contained no score copies. These are dependent robustness checks.

## Transfer of the previous whole-batch question

For comparison with [the earlier audit](../shared_order/README.md),
group original zero-based item IDs by integer division by 25. Here
the public reader knows exact exclusion counts per group and pays
for every row within an opened group. The holder knows every exclusion.
This is a different information and cost model from online inspection.

| Cohort | Policy | Separate DP union | Joint greedy | Proven minimum | Public lower |
|---|---|---:|---:|---:|---:|
| A | unchanged | 758 | 738 | 738 | 721 |
| A | present | 742 | 722 | 722 | 703 |
| B | unchanged | 699 | 627 | 627 | 627 |
| B | present | 683 | 611 | 611 | 611 |

The primary transfer criterion was met in both cohorts. The joint greedy
choice also attained all four minima. Individual proofs use the deterministic
DP tie convention from the prior study. With unchanged keys, separate
score bounds certify 396 of 465 and 1,242 of 1,953 pair directions.
Joint bounds certify 403 and 1,354, respectively. The unfiltered order is
recorded in each original field of [online.json](online.json).

## Reproduction

Run from the source directory. Python 3.12 with the standard library
suffices for the following checks using the stored inputs.

```sh
python3 -B -S benchmarks/live_rank/run.py
python3 -B -S benchmarks/live_rank/certificates.py
python3 -B -S benchmarks/live_rank/trim.py
python3 -B -S benchmarks/live_rank/sensitivity.py
```

For raw replay in a virtual environment install numpy==2.5.2,
scipy==1.18.0, pyarrow==25.0.0 and httpx==0.28.1. The first command
downloads 190 pinned files. Omit --fetch on subsequent runs. Use
a new output folder for each export. No downloaded code is executed.

```sh
python benchmarks/live_rank/sources.py --raw inputs/gsm --fetch
python benchmarks/live_rank/panel.py --raw inputs/gsm --export outputs/scores
python benchmarks/live_rank/independent.py
python benchmarks/live_rank/trim.py --export outputs/partial
python benchmarks/live_rank/optimize.py
```

The last command regenerates solver proposals and may select different
optima. [The numerical verifier](independent.py) uses NumPy without
importing the main implementation. It compares every deterministic path,
384 seeded stopping points and the 12 final counterexamples.

In the full distribution, from its root run

```sh
python3 -I -B -S live-example/read_proof.py --sha256 20c175fab12e7c22b4a6998dad72d0ed1f17022e2d6516a9c56f2bac18d19584
python3 -I -B -S live-example/read_proof.py --cohort initial --sha256 e7402ea0800379ce04bbe511535f4345168e7cec2a3d5948bf037c51e8054ab7
python3 -B -S source/benchmarks/live_rank/challenge.py --folder live-example
```

Add --app /path/to/reprocheck to the last line to test the installed CLI.
The full distribution includes the labels. The separate reviewer ZIP
contains only cohort B's matrix, the partial trace, its subset, proof
prices, verifier and instructions. The verifier treats the disclosed
decisions as trusted and does not independently validate the quality of
the underlying questions.

## Prior work and scope

[Active Testing](https://proceedings.mlr.press/v139/kossen21a.html)
studies efficient model evaluation. [Okanovic et al.](https://proceedings.mlr.press/v258/okanovic25a.html)
study selecting a model with a label budget. [Kuboyama, preprint §4.1](https://arxiv.org/html/2609.18622v1)
already constructs shared retrospective covering certificates. Our
specific evaluation combines unrestricted global item deletions,
an ordered prefix with ties, alternative completions at every unresolved
step and exact compression of the acquired trace. No claim of general
novelty or superiority over published methods follows from our controls.

We use previously published judgments. The number of queried decisions
in a replay is not a measure of reviewer time. Model-dependent screening
of the underlying dataset, shared questions, family overlap, historical
system versions and differences in run settings all constrain transfer.
The experiment bears on a fixed score table, with no population inference.
Software and analysis were developed with AI assistance. No independent
human replication was conducted.
