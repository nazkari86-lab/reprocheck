# External answer-key audit · ReproCheck 0.33.0

**Can reviewing only part of a benchmark move a model comparison farther
from a complete review?** Yes for the fixed screening rule and 5% budget
below. The full review is defined by published annotations and a specific
policy. It is not an assertion that the annotations are infallible.

## Evidence and sequence

* [Stanford HELM MMLU](https://crfm.stanford.edu/2024/05/01/helm-mmlu.html)
  provided the public instance and prediction files. The [catalog](catalog.json)
  lists 79 complete model runs from v1.0.0 through v1.13.0. We used default
  multiple-choice joint runs on the test split. One partial run covered 56
  subjects and was excluded. No model was called or trained.
* [CAIS MMLU](https://huggingface.co/datasets/cais/mmlu/tree/c30699e8356da336a370243923dbaf21066bb9fe/all)
  supplied the original questions, options and answer keys.
  [MMLU-Redux 2.0](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0/tree/372ea425445d51e1ba1188c56e5e893f8138621f)
  supplied the annotations (CC BY 4.0). See [Gema et al., NAACL 2025](https://aclanthology.org/2025.naacl-long.262/)
  for their human review procedure and limitations. This is secondary use
  of existing annotations. No new expert or user study took place.
* A [prior community exploration](https://www.openwitness.net/p/9106)
  already described a ten-voter HELM consensus screen against Redux.
  Its aggregate results were visible in advance. This is prior context,
  not independent confirmation. [Kim et al., ICML 2025](https://proceedings.mlr.press/v267/kim25e.html)
  also discuss correlated model errors. We fetched predictions directly from
  Stanford after an attempt to retrieve a compiled Git LFS copy returned 404.
* The [protocol](protocol.json) and selection were saved at local commit
  `3c9c0aa`. The ranking algorithm and outcome code were saved at
  `c6c7d17` and `ebafb16`. [Hashes of all 36 orders](order.lock.json)
  and [9,064 source digests](sha256.json) were committed at `b12264f`
  before opening annotation fields. The screening reader requested only
  the original question, choices and answer columns from Arrow. The raw
  files had already been downloaded. These are records of local sequencing,
  without external registration or an independent timestamp.

## Which records survived?

Matching required the same subject, whitespace-collapsed and case-folded
question and ordered options, and the same original key. Every occurrence
of a duplicate item was excluded. The original test had 14,042 rows and
13,988 unique eligible keys. Redux had 5,700 rows, 5,674 unique keys and
5,656 with an original match. The intersection with all 79 systems
retained **5,653 questions** in 57 subjects. We read 1,109,318 HELM
prediction rows and retained 446,587 observations. The raw results and
individual questions are not redistributed.

For each item, one exact string after trimming was mapped to A–D.
The 2,890 other responses were treated as incorrect. The supplied
exact-match grades were reproduced on every retained row. Among
14,891 repeated nonempty (item, response) groups there were **zero**
mixed scores. The conflicting-grade mechanism from the earlier GSM8K
example did not replicate here. Expert disagreement with the key is a
separate mechanism that consistent scoring cannot detect.

## Test of the ordering rule

The ten highest-scoring models from 37 early runs voted on potential
alternative answers. Evaluation used the 42 later systems (861 pairs).
The later predictions are known when computing influence. Their votes
are excluded from the consensus score. Releases can share model families,
training data or identical output patterns.

For one item, c is the largest number of voters agreeing on the same
non-key alternative. For a target pair with a and b successes unique to
each system, define a proximity weight as the integer part of 1,000,000
divided by (1 + absolute distance of |a−b| from round(1.96√(a+b))).
Sum weights over pairs for which exactly one system got this item right.
The combined heuristic multiplies that sum by (1+c)^4. This approximation
is used only for screening. All statistical decisions use the exact
conditional two-sided McNemar test at 0.05. A second analysis uses Holm
across all 861 pairs within each scenario. Test decisions are descriptive
given these fixed items. No independence across pairs or questions is
established.

A review removes a question only if its published label is
`wrong_groundtruth`. Among 5,653 questions, 106 carry that flag. The
reference removes all 106. A captured event is a reviewed flagged item
paired with a model comparison in which the two original scores differ
on the item. The same pair can contribute on multiple items. Gap error
is the sum across pairs of absolute differences between partial and full
review in the **signed number of correct answers gained by one model
over the other**. It is measured in counts, without dividing by test size.

| 283 reviews (5% rounded up) | Flags | Events out of 14,472 | Gap error ↓ | Individual decisions differing from full review ↓ |
|---|---:|---:|---:|---:|
| No review | 0 | 0 | 2,838 | 3 |
| Combined | 18 | 3,952 | 2,976 | 4 |
| Consensus | 60 | 3,677 | 3,097 | 3 |
| Influence | 4 | 1,714 | 2,608 | 2 |
| Unweighted discordance | 2 | 881 | 2,829 | 3 |
| Random, mean of 32 orders | 4.78 | 525.41 | 2,802.59 | 3.16 |

The fixed primary comparison against consensus passed on both endpoints
(275 more events and 121 lower gap error). It passed in 56 of 57
leave-one-subject-out checks with rankings held fixed. Omitting elementary
mathematics removed the event advantage. This sensitivity analysis does
not amount to 57 independent replications.

**The combined method is a poor default for estimating the full-review
gaps at 5%.** Its gap error exceeded that of no review and all but two
random orders. It recovered one of three individual decision changes
and introduced two spurious ones. With Holm the counts were two and one.
Oppositely directed errors can cancel before either is corrected. A review
that captures more discordant events need not improve the net comparison.
No order was selected or tuned after observing these results.

## What an omitted question can change

This post-analysis extension uses only the current unique-success counts
x and y and the numbers u and v of those successes still unreviewed.
Excluding an unreviewed question can subtract at most one from one count.
Ties change neither count. For a significant result with x > y, the
cheapest route to non-rejection removes only x-side successes, stopping
no later than equality. An exclusion on the other side can only increase
the evidence for x while x leads. For a non-significant result, test each
direction by removing only successes of the opposing system. In that
direction rejection is monotone, so binary search gives the least number
of omissions. Every proposed removal is feasible by choosing these
distinct eligible questions. The same proof holds with x and y exchanged.
The test is the doubled smaller fair-binomial tail, capped at one.
Adding a success on a side increases its one-sided evidence, as follows
by conditioning on the new fair coin toss.

At 283 combined reviews, 88 flags remained. Even if those 88 questions
could be chosen arbitrarily among all unreviewed questions, **689 of 861**
individual decisions could not change. Consensus left 46 flags and protected
755 decisions at that smaller limit. Those limits use hindsight. At the
same fixed limit of 10 both protected 840 decisions, but that limit was
too small for either observed remainder. Counts are per-pair guarantees.
They cannot be combined into a claim that all vulnerable pairs can change
simultaneously. These bounds concern exclusion only and do not use Holm.

## Replacing keys

Removing 106 flagged questions changed three individual and three Holm
decisions (different pairs), with zero changes to the sign of the observed
gaps. Removing all 368 non-ok annotations, including clarity issues and
requests for expertise, changed eight decisions in each mode and reversed
six leaders. This broader rule does not identify 368 wrong keys.

When replacing a flagged key, the broad scenario permits every letter
other than the original. Across 861 pairs, 44 individual decisions were
undetermined and none were forced to change. The conditional scenario
also restricts the choice by Redux suggestions using the union of literal
letters, exact unique option text and feasible zero- or one-based single
digits. Remove the original key from that set. If it is empty, allow
all three alternatives. This is an explicit interpretation of a field
with varying encodings.

| Interpretation | One allowed | Two allowed | Three allowed | Decisions changed by replacing only singletons, individual / Holm |
|---|---:|---:|---:|---:|
| Literal single digits as specified | 73 | 12 | 21 | 5 / 6 |
| Also normalize integral floats, exploratory | 82 | 18 | 6 | 4 / 7 |

The raw suggestions included 55 letter strings, 29 digit strings, two
integers, 15 floats and five absent values. Initial code in `a41fe40`
mistook an integer zero for absence. Commit `447a0fa` fixes that issue
and adds the separate float analysis. Main exclusion endpoints, random
orders and the unrestricted replacement results were unchanged.
The conditional bounds permit 12 undetermined decisions and force one
change under either decoding. The single-pair example in the UI was
chosen after seeing the results. It does not survive the full-family
correction in the original or exclusion condition.

For a shared answer key on one question the signed contribution to a
pair is −1, 0 or +1. Take its smallest and largest feasible values. For
the whole dataset their sums are sharp gap endpoints. In each direction
the strongest evidence is attained at the corresponding endpoint.
For the weakest evidence follow a path from the lowest assignment to
the highest, switching one item at a time. If it crosses zero, each step
changes the gap by at most two, so a gap of zero or one in absolute value
is attainable and gives p=1. Otherwise the nearer endpoint is optimal.
The CLI returns attainable discordant counts even when zero is impossible.
This proof assumes independent choices across questions, with a common
key for both systems on each question. It does not optimize one common
assignment across 861 pairs.

## Recompute

From the extracted package root, run the offline aggregate verifier on
Python 3.11 or newer. It recomputes both test modes for four rankings and
eight budgets, checks 23,409 small omission problems by enumeration, and
checks the supplied transition counts. It does not regrade raw answers,
authenticate the sources or establish that ranking hashes predate labels.

```sh
python3 -I -S source/benchmarks/key_audit/verify_offline.py
```

For full replay from the repository root (or the packaged source directory),
use Python 3.12, about 1.4 GiB of local data and a network connection for
the initial 9,064 files. Omit --fetch for a previously populated directory.

```sh
python3 -m venv .venv-replay
. .venv-replay/bin/activate
python -m pip install -e . numpy==2.5.2 scipy==1.18.0 pyarrow==25.0.0 httpx==0.28.1
python benchmarks/key_audit/replay.py --raw outputs/key-inputs --fetch
```

[Summary](results/summary.json) · [Pairs](results/pairs.json) ·
[Partial counts](results/counts.json) · [Random controls](results/random.json) ·
[Omission limits](results/stability.json). Counts are current x,y and
unreviewed u,v. Model index pairs use the target order in order.lock.json.

Codex (GPT-6) designed the screening rule, implemented the code, performed
the analysis and wrote this technical documentation. Two native GPT-6.1-sol
reviews checked the annotation documentation and independently reconstructed
the rankings and primary counts with inline Python, NumPy, SciPy and Arrow.
The latter checked 23,305 raw cells across 79 models and three subjects.
No independent human replication of the implementation, measured reviewer
time or student contribution is established by these runs.
