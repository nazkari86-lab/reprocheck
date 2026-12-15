# Which disputed questions must a reviewer settle?

Technical verification record for ReproCheck 0.55.0. The code, experimental
design, analysis and this record were prepared with AI. This is a retrospective
replay of frozen public data. No human adjudicator participated in this project.

## Decision and result

Four systems answer 11,759 questions in six languages. A source can stay as
published or receive one specific intervention shared across languages and
models. We want every pair's win, tie or loss in each of fourteen subjects
and across subjects, per language and pooled. That gives 15 × 7 × 6 = 630
correlated comparisons. Scores are unweighted hits. Removing one question
also removes it for everyone, preserving the comparability of denominators.
This audit certifies comparisons only. It does not certify exact scores.

For the [fixed primary list](protocol.json), **21 of 50 judgments suffice
and all 21 are necessary**. In the 50 binary decisions there are
1,125,899,906,842,624 possible assignments. Only five questions change an
outcome on their own at the archive key. The other sixteen necessary questions
would be missed by inspecting isolated effects. Asking about every nonzero
margin effect would require 42. The locally fixed target of at most 25
was met. This is a 58% reduction against settling all listed cases and 50%
against the nonzero rule. No hours of work or error rates were measured.

Example of an interaction: the overall physics hits for Aya and Gemma are
1,897 and 1,891. Excluding 8745 and 8935 makes them equal at 1,891.
In that context excluding 9668 puts Gemma ahead. Excluding 9668 alone
changes none of the 630 outcomes. [report.json](report.json) gives two
explicit completions for every necessary decision.

| Fixed list of plausible interventions | Size | Affect some gap | Individually change a result | Required | Possibly changed comparisons | Changed if all applied | Strict reversals if all applied |
|---|---:|---:|---:|---:|---:|---:|---:|
| Replace 13 keys and withdraw 37 | 50 | 42 | 5 | 21 | 5 | 4 | 1 |
| Only replace the 13 keys | 13 | 13 | 1 | 1 | 1 | 1 | 0 |
| Withdraw those 50 | 50 | 39 | 4 | 17 | 5 | 4 | 1 |
| Withdraw all 87 open issues | 87 | 69 | 9 | 35 | 9 | 6 | 2 |
| Transfer every exact upstream change | 13 | 13 | 2 | 5 | 1 | 0 | 0 |

The two lists of thirteen have different origins. In the primary run the
three tie transitions involve Chinese chemistry, Spanish engineering and
Swahili math. The strict reversal is Aya versus Gemma in pooled physics
(1,886 versus 1,887 after the interventions). Phi-4 mini stays first there.
The fifth mutable comparison is Gemma versus Phi-4 mini across subjects
in Chinese. Applying all interventions leaves its sign unchanged.
The [controls](controls.json) also retain the single-duplicate, metadata
and empty reverse controls. There were no exact rows already using the
new key among the version changes selected below.

## What is optimal and how to check it

Fix the public predictions, item grouping and binary alternatives in advance.
The review list must be fixed before the answers arrive. Every assignment
is possible. Assignments in one scope restrict to the issues in that scope.
Because all other bits can be set to zero, a local witness extends to the
entire panel. A question is indispensable if two assignments differing
only on it give different outputs somewhere. Omitting such a question
makes those assignments indistinguishable. Conversely, when two assignments
agree on all indispensable questions, change the other bits one by one.
By definition each step preserves every output. This proves sufficiency,
necessity and uniqueness for the fixed-list problem. An adaptive reviewer
may stop sooner on some paths. Dependencies among admissible actions,
multiple possible fixes, absolute accuracy, soft weights or changing the
target set can change the answer.

For a pair let m be the original signed gap and d_i the additive change
made by accepting issue i. The lowest attainable margin is
L = m + Σ min(0,d_i). All integer counts by final margin are coefficients of

    P(x) = product_i (1 + x^|d_i|)

with exponent t meaning gap L+t. A zero step doubles every count. Skip
a comparison when both endpoints have the same sign. For a nonzero
a = |d_i|, divide P by 1 + x^a. If p_t is a coefficient of P, recover
the quotient from q_t = p_t − q_(t−a), with out-of-range coefficients
zero. Summing q_t for −a ≤ L+t ≤ 0 counts the contexts in which toggling
this decision changes sign, including entry into or exit from a tie.
The same quotient works for equal magnitudes. Flipping the orientation
of negative steps is a bijection. Holes in the support matter, so a
continuous interval test alone can overestimate the list. For a needed
question a second signed subset calculation keeps a shortest path to each
reachable sum and supplies the other accepted IDs in a concrete witness.
Witnesses need not minimize the number of contextual decisions over every
scope. The list size guarantee holds over all scopes.

For k issues, W = Σ |d_i| and r distinct positive magnitudes, the decision
counts use O((k+r)(W+1)) integer operations and O(W+1) working entries per
pair after accumulating the steps. Integer sizes grow with k. Each generated
context costs another O(k(W+1)) operations with bit masks. Counts are
combinatorial, not estimates of reviewer behavior. The generating-function
idea has precedents in [voting power calculations](https://www.lse.ac.uk/cpnss/assets/documents/voting-power-and-procedures/publications/2002/leech2.pdf).
The implementation applies it to three-valued outcomes, multiple shared
views and review witnesses. There is no claim of mathematical priority.
The [lineage study](https://provingoffice.com/benchmark-maintenance/)
already explains why flags should be traced and reviewed individually.

## Where the data come from

- The [MMLU-ProX benchmark](https://aclanthology.org/2025.emnlp-main.79/)
  and [gililior's archived predictions](https://huggingface.co/datasets/gililior/mmlu-prox-eval-predictions/tree/7ed529332cc75dfa3700ee35cbfb802d54f779a3)
  supply all fourteen archived categories. These are the same four systems
  and six languages used in the preceding [translation study](../translations/README.md).
  We pinned 336 prediction files plus 24 run summaries (2,304,844,923 bytes).
  We checked every original hit and all 336 published accuracies to 1e−12.
  No new model runs. There were 34,347 invalid predictions and 103 other
  responses pointing to empty answer slots, all scored wrong.
- [Jonny Nadeau's audit](https://github.com/nadeaujonny/physics-benchmark-audit/tree/726d37035aa87ac994f9be13bfaf9006ec1a6afc)
  supplies the ProX crosswalk and both MMLU-Pro issue tables. The author
  [describes hand recomputation](https://github.com/TIGER-AI-Lab/MMLU-Pro/issues/85)
  and [documents the transfer check](https://github.com/weihao1115/MMLU-ProX/issues/5).
  This is an external report, without a second expert consensus established.
  The repository also records AI assistance. Ninety would be the wrong
  denominator. Of 89 crosswalk rows, 6492 is absent and 6491 is explicitly
  treated separately. For the remaining 87, match both IDs, source and
  archived letter. Apply the recorded replacement only for the four
  specified types. Withdrawal of 37 items marked as having no correct option
  is our policy. Another 37 are outside that policy. This selection differs
  from the audit author's aggregate categories.
- Both sets of tables are attributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The derived files transform IDs, keys, issue types and response codes,
  omitting original question text and model prose. Respect the underlying
  benchmarks' terms. The hashes for all models' prompts and options agree
  within each language. Keys and both IDs agree across all 24 runs. This
  does not show that meanings or correct answers are translation-invariant.
- The local plan was committed at `dad99b2` after reading the three audit CSVs,
  earlier data and run summaries, before measuring the crosswalk's impact or
  collecting the remaining eight subjects' item files. There is no external
  timestamp or blind holdout. The controls based on index drift and the exact
  fourteen upstream replacements were added after initial collection checks.

## A real update with a counterfactual downstream effect

Three upstream snapshots are pinned in [history.py](history.py) from
[November 2024](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/tree/014c8cf520218fc7f1ecec95c691a83ae5b8ba14),
[April 2025](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/tree/475d58ba0cc18a15fd5d4221f41919199e692331)
and [May 2026](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/tree/b189ec765aa7ed75c8acfea42df31fdae71f97be).
Fourteen keys changed with identical content and source. Another 158 IDs
changed both their answer letter and content and were excluded. For 13
the old key, source, exact English text and ordered options also match the
ProX trace. ID 6503 fails the content check. Twelve matching changes are
in health and one elsewhere. This substantiates version changes only.

Pro 6491 used F and later G. Archived ProX 6192 uses F. In the Chinese health
view, Llama and Gemma have 201 and 200. Transferring only this update
would make those totals 200 and 201. Transferring all matching updates
would make them 204 and 203. The original order returns. Of 4,096 subsets
in this subject, 2,560 leave Llama first, 640 put Gemma first and 896 tie
them. The archived model outputs are frozen. The original authors did
not publish the hypothetical downstream rescoring. Calling F an error or
claiming a particular causal direction of re-keying would overstate the
evidence. ProX may simply have retained an older version.

In chemistry, Pro 3983 and ProX 3787 record the letter C but zero-based
index 1 in earlier sources. The index conflict was [reported upstream](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/discussions/30).
The last Pro release uses index 2 and has one fewer option. Our archived
scoring target is C. Using index 1 instead would change scores without
a single changed comparison. The sole cross-language slot mismatch in the
matched panel is biology 3299, missing I in Chinese. The shared allowable
letters are the intersection. This question has no proposed action.

## Correction to 0.54

The earlier stress test allowed all A–J keys. In total, 1,934 of the 11,759
source questions here have fewer than ten slots in the intersection.
The [repair log](slots.json) covers 402 sets of pair curves and 846
scenarios including repeated cases. In 48 scenarios an earlier example used
a padded slot. Restriction to actual choices leaves every reported radius
and pair curve unchanged. Both readers use the repaired edits. The original
0.54 tables remain frozen to allow comparison. They are not the corrected
examples. The 756 distinct browser paths replay the edits with slot checks.

## Reproduce

With ReproCheck installed, from the repository root:

```sh
python3 -I -S -B benchmarks/errata/check.py
reprocheck order-errata --panel benchmarks/errata/panel.json > audit.json
reprocheck order-errata --panel benchmarks/errata/panel.json --check audit.json
python3 -B benchmarks/errata/replay.py
python3 -m pytest tests/test_errata.py tests/test_translations.py
```

The first command needs only Python 3.11+ and the five pinned JSON files.
It recalculates published scores from extracted codes, the review lists
under eight policies by signed subset counting without polynomial division,
all primary pivotal counts and counterexamples, plus all 4,096 health
combinations. It does not contact publishers or establish semantic quality.
CLI verification recomputes deterministic results and can additionally
bind the panel by trusted canonical SHA-256 with `--sha256`.

To verify against original data use a new, empty local directory with curl
and PyArrow 25.0.0. Existing compact files are reused after digest checks.
A fresh collection uses about 2.32 GB of network traffic.

```sh
mkdir -p /tmp/rc55-upstream
python3 -B benchmarks/errata/collect.py /tmp/rc55-upstream/data
python3 -B benchmarks/errata/assemble.py /tmp/rc55-upstream/data
python3 -B benchmarks/errata/history.py /tmp/rc55-upstream /tmp/rc55-upstream/data
```

The input [example](../../examples/errata.json) has unique model and language
names, a mapping of subject names to rows and a list of edits. Each row is
`[id,key,answersByLanguage,availableLetters]`. Each answer string follows
model order. A dash is invalid. An omitted fourth member means A–J. Each
edit is `[id,newLetter]` or `[id,"~"]` for withdrawal. Each ID occurs only
once across all subjects. Maximums are 32 subjects, 3,000 sources per subject,
25,000 total, 12 models, 10 languages and 128 binary decisions. In the report
`*` means pooled. In each scope, pivotal context counts are relative to the
other issues in that scope, including zero effects. A witness uses the listed
other edits and retains every additional key. A dropped answer cannot earn a
hit, even on an invalid prediction.
