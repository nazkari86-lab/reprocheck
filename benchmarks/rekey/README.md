# Checking a leaderboard after single-answer key changes

Engineering record for ReproCheck 0.42.0. The reader has the old binary
grades and a trusted edit list. How much more evidence must the holder
release to establish the new ordered top k, including all cutoff ties?

## What changed

In the 42-run MMLU panel, 33 questions with unresolved replacement keys
are dropped in every policy comparison below. The remaining 73 flagged
items admit one replacement under the specified rule.

| Treatment of those 73 items | Gemini 1.5 Pro 002 | DeepSeek V3 | Leader of this pair |
|---|---:|---:|---|
| Keep the old key | 4,914 | 4,919 | DeepSeek by 5 |
| Drop | 4,900 | 4,903 | DeepSeek by 3 |
| Replace and rescore | 4,951 | 4,949 | Gemini by 2 |

These are fixed-panel hit counts. The last row adds 51 and 46 hits to
the deletion counts. Claude 3.5 Sonnet (2024-10-22) keeps first place under
the replacement rule. In the early GSM8K runs, replacing six keys brings
Palmyra X v2 into a three-way tie at 685 for fifth, compared with two
Claude identifiers at 682 after dropping all six. The later GSM8K ordered
top five is unchanged between these two policies. A different numerical
extraction rule changes both GSM8K rankings. No interpretation of a model
family's general ability follows from this comparison.

## Evidence contract

* The original binary table, the exhaustive list of changes and each opened
  bit are trusted. Every replaced item has a different unique correct key,
  with fixed predictions and grading semantics. A former hit necessarily
  scores zero. For an old miss either bit is possible. This models at least
  one response that misses both keys. With only two valid answers and no
  abstentions, a former miss must become a hit and these minima do not apply.
* The checker knows no answer-equivalence constraints, totals, side channels
  or nonbinary feedback. Hidden bits vary independently. Disclosing a single
  updated grade costs one. Index selection carries no extra message. Costs
  exclude the old table and edit list, filenames and bytes, original
  annotation effort and the holder's complete rescoring. This is an offline
  minimum disclosure problem. No claim of fewer human checks is made.
* Pins bind exact CSV bytes and k. A digest helps if received independently.
  It cannot establish who produced the grades or authenticate the source.
  Restrict inputs to files you trust. The full example package intentionally
  includes the truth to allow recalculation. The small reader kit omits it.

## Derivation and public optimality test

For model j let b be its fixed hits on unchanged items, u its number of
old misses on replacements, x its revealed new hits and y its revealed
new misses. Its attainable hit interval is [b+x, b+u−y]. Every endpoint
is attainable simultaneously because the unrevealed cells are independent.
Take the provisional prefix with all hidden bits zero. A strict comparison
requires the lower endpoint of its leader to exceed the other upper endpoint.
A reported tie requires identical point intervals. Check consecutive groups
and compare the last group to each outsider. Transitivity suffices. On
failure, raising a single column to its upper endpoint breaks at least
one comparison. [The reader](reader.py) tests those extrema directly.

To minimize disclosure for a known final ranking, first open every unknown
cell in every reported tie. This is mandatory under independence. Treat
these models as fixed for the rest of the argument.

For a strict edge from a to j let d_j be the positive part of
1 + upper(j) − lower(a) before any optional openings. An opened hit on a or
an opened miss on j pays one unit of that demand. A further opening of the
other type cannot help that edge. The upper-bound role of a model uses
misses and its lower-bound role uses hits. The actual cells in these two
roles are disjoint, so costs add across consecutive levels. A tie is already
fixed and costs nothing more.

When one leader faces several outsiders, let H be the number of actual
available hits on the leader, zero if fixed. For x of those hits the cost is

    x + sum over j of max(0, d_j − x).

Choosing x = min(H, max d_j) attains the minimum. Up to that point each
successive leader hit covers at least one remaining demand and cannot
increase total cost. Beyond it the cost rises. The residual requirements
are feasible because the actual full ranking is strict against every
outsider. For a fixed right endpoint that residual must be zero. This also
covers one strictly lower neighbor. The final group may have no outsiders.
The [implementation](../../src/reprocheck/repair_order.py) opens the
lexicographically earliest available cells within each quota.

**Public lower bound.** A partial certificate may conceal available hits.
Use the largest H consistent with the visible cells, assigning every unseen
grade one. Certification guarantees this completion has exactly the same
order. More available leader hits cannot raise the minimum in the expression
above. The decreased supply of misses still suffices because the fully
assigned order is feasible. All tied models are already fixed. This single
completion simultaneously attains every optimistic bound. Thus the reader
gets the smallest possible full-data optimum across compatible completions.
When it equals the displayed proof size, no shorter disclosure can work.

## All 18 cases

The first five places are the primary endpoint. Full counts only old misses
on replacements. First reveals all such grades on the actual prefix plus the
fewest necessary outsider misses. Random is the median first certification
point over 32 permutations, sorted by SHA-256 of seed/row/column with
zero-based integers and seeds 0 through 31. Holder minima use all true grades
to choose the subset. These baselines have different information access.

| Panel | k | Full | First | Random | Minimum | Public lower bound |
|---|---:|---:|---:|---:|---:|---:|
| initial | 5 | 164 | 36 | 158.5 | 19 | 19 |
| initial | 1 | 164 | 6 | 0.0 | 0 | 0 |
| initial | 10 | 164 | 51 | 158.5 | 19 | 19 |
| later | 5 | 303 | 25 | 294.5 | 15 | 15 |
| later | 1 | 303 | 5 | 0.0 | 0 | 0 |
| later | 10 | 303 | 49 | 295.5 | 25 | 25 |
| redux | 5 | 2528 | 306 | 2479.0 | 198 | 198 |
| redux | 1 | 2528 | 65 | 2258.0 | 54 | 53 |
| redux | 10 | 2528 | 595 | 2479.0 | 343 | 343 |
| initial-regex | 5 | 164 | 31 | 152.5 | 14 | 14 |
| initial-regex | 1 | 164 | 6 | 0.0 | 0 | 0 |
| initial-regex | 10 | 164 | 51 | 152.5 | 14 | 14 |
| later-regex | 5 | 303 | 25 | 294.5 | 15 | 15 |
| later-regex | 1 | 303 | 5 | 0.0 | 0 | 0 |
| later-regex | 10 | 303 | 49 | 297.0 | 27 | 27 |
| redux-float | 5 | 2871 | 346 | 2786.5 | 230 | 230 |
| redux-float | 1 | 2871 | 73 | 2594.0 | 62 | 61 |
| redux-float | 10 | 2871 | 675 | 2788.5 | 410 | 410 |

The two GSM panels need zero new grades to establish the winner under
both parsers. The release never needs more disclosures than First in the
study. A universal comparison against proof construction with additional
trusted aggregates would require a different cost model.

### Why a shortest certificate need not prove its own minimality

This [follow-up](supplement.json) was added after seeing the two gaps.
For the primary Redux winner the fixed score is 4,908. The two tightest
rival upper scores are 4,959 and 4,960. The demands are 52 and 53.
There are only 51 actual new hits for the winner. The holder can prove
first place with 51 hits and three rival misses, for a total of 54.
The reader sees a world in which the winner could have an extra hit.
There, 52 hits and one rival miss would suffice.

The winner has 11 still-hidden misses. Even after showing everything
except any one of them, that one could be a hit. Opening **all 11** forces
the true cap, so the extended certificate uses 65 grades to establish
the minimality of the original 54. For the expanded parsing policy the
corresponding sizes are 62 and 73. [Independent checks](independent.py)
cover all 4,096 winner subsets across both policies and explicitly construct
22 [alternative worlds with smaller certificates](supplement-results.json).

## Provenance and limits

The [local specification](protocol.json) was saved at 16a753f before the
new ranking results. The data, exclusion outcomes, historical parser
replay and earlier MMLU paired tests were known. This is a retrospective
engineering experiment with reused questions and models. There is no
external registration, human replication or blind prospective trial.

* The [earlier HELM Lite extraction](../live_rank/README.md) pins Stanford's
  instance and prediction files, original GSM8K and
  [GSM8K-Platinum](https://gradientscience.org/gsm8k-platinum/). We verified
  all 190 files, the item joins and 94,000 original hit indicators. The 31
  initial and 63 later runs share 1,000 items. Of these 84 were absent in
  Platinum and six had different final keys. Their original zero-based IDs
  are 288, 403, 454, 649, 823 and 1309. No revised text in the intersection
  preserved the parsed key. We use only the final number, leaving model
  responses unchanged.
* The historical [HELM scorer](https://github.com/stanford-crfm/helm/blob/main/src/helm/benchmark/metrics/evaluate_reference_metrics.py)
  uses an unescaped dot and permits comma-only matches. The exact parser
  is in [inputs.py](inputs.py). We kept these behaviors after checking
  original grades. The regex sensitivity follows [HELM issue 4337](https://github.com/stanford-crfm/helm/issues/4337).
  That issue had already identified the extraction problem in a different
  selection of 90 runs. Our 94-run comparison changes 164 old misses to
  hits and one hit to a miss. The alternative was applied before rescoring
  and defines its own original matrix. Its accuracy as a human evaluator
  is unknown.
* The [previous MMLU join](../key_audit/README.md) pins all 9,064 files
  from Stanford HELM, CAIS and [MMLU-Redux 2.0](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0).
  The 42 target runs on 5,653 rows use the same exact-match grades and
  index hashes. IDs are zero-based positions in the sorted, matched panel.
  For 106 wrong_groundtruth suggestions we use the union of valid
  letter, unambiguous option text and zero-/one-based digit interpretations,
  removing the old key. No match leaves all alternatives possible.
  Replace only a singleton and discard the rest. The main rule replaces 73
  and drops 33. Treating integral floats as digits instead gives 82 and 24.
  This interpretation leaves other error types untouched. These counts are
  conditional on our policy. See [Gema et al.](https://aclanthology.org/2025.naacl-long.262/)
  for the review process. Derived Redux flags and scores are transformed
  from the cited data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* [Northcutt et al.](https://arxiv.org/abs/2103.14749) examine test label
  errors and benchmark rankings. [Query-Competitive Sorting with
  Uncertainty](https://arxiv.org/abs/2012.09475) studies queries that
  reveal uncertain item values. Here an opening reveals one summand of
  one corrected score. We make no priority claim for the general ideas.

## Repeat

From the repository root or the extracted source directory with Python
3.11 or newer, NumPy, SciPy (including milp), PyArrow and httpx installed,
run the following. The first two steps access public storage and can be
skipped for already populated caches.

```sh
python -B benchmarks/live_rank/sources.py --raw /tmp/gsm-cache --fetch
python -B benchmarks/key_audit/acquire.py --raw /tmp/mmlu-cache
python -B benchmarks/rekey/inputs.py --gsm /tmp/gsm-cache --mmlu /tmp/mmlu-cache
python -B benchmarks/rekey/run.py --export /tmp/repair-tables
python -B benchmarks/rekey/independent.py
python -B benchmarks/rekey/challenge.py --folder /tmp/repair-tables --app /path/to/reprocheck
python -I -S -B benchmarks/rekey/reader.py --folder /tmp/repair-tables --name later --sha256 75417f9b0e06fc39d21bafed217366c93d83925e682b9f08f78171fe44d2e20f
```

Use a fresh export directory. The [fixtures](fixtures.json) suffice from
the fourth command onward. Stored hex masks use the least significant bit
for row zero. The independent program uses a binary variable for each grade,
all relevant model pairs and two integer programs per case. The optimality
argument above uses integer counts. Solver diagnostics provide a separate
numerical check. [Small tests](../../tests/test_repair_order.py) enumerate
possible complete and partial tables. The standalone reader needs only the
three public CSVs, Python and an optional trusted pin. The full [report](report.json)
includes every disclosure, baseline sample and ranking.
