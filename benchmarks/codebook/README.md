# Prediction identity before ranking

A leaderboard can pass every accuracy check while its inputs disagree with another release.
This audit separates three questions. Do two files contain the same numbers? Can
their predictions be aligned after relabeling? Does the comparison of models
survive the change? The first two questions can be answered without ground truth.

## Two findings in public releases

The [locked comparison](lineage.json) followed the range anomaly in
[the earlier ImageNet audit](../reassessment/README.md). Changing only
column 59 of the [DS3Lab file](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets/imagenet)
by +1 reproduces the entire 40,800,128-byte [ModelSelector file](https://github.com/RobustML-Lab/model-selector/tree/6aa57e5750153bccb04c9e96946b726d14f5d3f1/resources/datasets/imagenet).
The other 5,050,000 cells are unchanged. Both oracle paths resolve to the same Git blob.
The disputed column scores 556 versus 37,387 correct on those same 50,000 rows.
[Raw and normalized hashes](results/comparison.json) identify the specific files.
These are shared predictions. The finding neither verifies the author's intent
nor provides an independent replication of inference.

The [ModelPicker directory labeled ImageNet](https://github.com/easeml/modelpicker/tree/4417c53ac8b8ceb94e7050b88b16e227659ad84a/data/imagenet)
lists 102 models and 50,000 reference labels in 1–1,000. Its prediction CSV
is 10,000 × 80 with 86,668 zeros in 4,591 rows. The
[interactive program](https://github.com/easeml/modelpicker/blob/4417c53ac8b8ceb94e7050b88b16e227659ad84a/modelpicker.py)
reads predictions and the class list separately. This audit never scores
that CSV against the incompatible oracle. It establishes no use in a paper.

After observing the shape we [selected two same-size controls](shape.json).
Every integer matches [CIFAR-10 5592](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets/cifar10_5592)
in order. For [CIFAR-10 4070](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets/cifar10_4070)
451,711 of 800,000 cells match, with 63 whole rows and zero whole columns.
This is an exploratory search over two candidates. Direct equality suffices
for both release findings once the transformation is specified.

## What a proof means

Write a matrix as A[i,j] for row i and model j. A witness supplies permutations
r and c of rows and models. For every model j, a bijection f_j between observed
vocabularies must satisfy B[r(i),c(j)] = f_j(A[i,j]) for every i. This tests
whether each model partitions the same rows together. As an example, two
classifiers can systematically disagree on every class and still induce the
same partition. Always check literal agreement, offsets and the meaning of the
labels before transferring a score. A proof cannot certify source attribution,
semantic agreement or independence. It can expose a linkage between rows.

The solver uses established [color refinement](https://arxiv.org/abs/1502.01255)
ideas on row and class partitions. The project contribution here is a
release-specific problem, a conservative solver, a small checkable witness
and an analysis of ambiguity. No claim of a new graph isomorphism algorithm.

1. Each model has a sorted list of observed class sizes. Row permutations
   and code renaming preserve this list. Distinct multisets of lists prove
   incompatibility. A list occurring once on each side forces that model pair.
2. Start all rows with the same color. At every forced model pair, give each
   class the multiset of previous row colors inside it. Extend each row color
   by these class descriptors. Both tables share the same exact dictionaries.
   By induction every valid correspondence preserves the new colors.
3. Different color multiplicities prove incompatibility. After at most three
   rounds pair tied rows in input order. Align models by equality partitions
   written in order of first appearance. If this fails return `unresolved`.
   The search may miss a valid witness. A balanced binary column is a simple
   counterexample. A mismatch after a greedy choice cannot prove inequality.
4. The verifier checks the two SHA-256 hashes, both permutations, a consistent
   forward map and injectivity for every column. Since every row is visited,
   every observed output code is reached. Positive verification is linear in
   the number of cells for ordinary dictionary operations. Search includes
   sorting class descriptors. The verifier does not use search or trust a
   score, model name or reported ambiguity bound.

A row with a unique invariant color has a forced target. Any pair of identical
rows can be exchanged in a valid witness. Hence the number of uniquely colored
rows is a lower bound and the count of rows with no literal twin an upper bound.
The bounds concern positions within these two files, regardless of image identities.

## Stress tests and failure modes

[Protocol](protocol.json) fixed before reading four additional panels in the
[ModelSelector data release](https://github.com/RobustML-Lab/model-selector/tree/6aa57e5750153bccb04c9e96946b726d14f5d3f1/resources/datasets).
[All outcomes](results/stress.json) include unsuccessful controls. Each positive
uses a synthetic row permutation, column permutation and separate code permutations.
No training or tuning is performed. The first two columns of numbers below show
the row count and the exact number of forced rows.

| Published predictions | Rows | Forced | Verified cells | One new code | Within-column swap |
|---|---:|---:|---:|---|---|
| ImageNetV2 Matched frequency | 10,000 | 7,960 | 1,140,000 | distinct | distinct |
| ImageNetV2 Threshold 0.7 | 10,000 | 7,318 | 1,140,000 | distinct | distinct |
| ImageNetV2 Top images | 10,000 | 6,714 | 1,140,000 | distinct | distinct |
| PACS | 9,991 | 3,794 | 299,730 | distinct | distinct |

Ordered equality missed all four transformed copies. Histogram equality alone
accepted all four within-column swaps. Refinement separated all four. The three
pairs of unmodified V2 panels also differed. Every model histogram was a unique
anchor in each of the four panels, making alignment easier. No frequency of
real mistakes can be inferred from these selected panels and generated tests.

[Exact small cases](../../tests/test_table_match.py) enumerate four-row,
two-model binary partitions modulo independent label flips. Across 4,096 ordered
pairs the search gave 696 verified correspondences, 3,082 proven differences and
318 unresolved cases. Exhausting both model orders and all 24 row permutations
verified each decisive call and every reported forced-row interval.

## Do repeated predictions inflate the effect?

The [post-hoc analysis](ties.json) was motivated by a 22-row gap in the general
solver's bounds. Ten pairs of named columns agree on all 50,000 predictions.
There are 92 literal response vectors, 92 equality partitions and 92 binary
correctness vectors in each release. Distinct names are preserved in the
[results](results/multiplicity.json). Equal outputs on these images do not
establish shared model weights.

| Unit of ranking | Bonferroni divisor | Rank in DS3Lab | Rank in ModelSelector | Significant reversals |
|---|---:|---:|---:|---:|
| All named columns | 5,151 | 102/102 | 36/102 | 66/101 |
| One per response vector | 5,151 | 92/92 | 27/92 | 65/91 |
| One per response vector | 4,186 | 92/92 | 27/92 | 65/91 |

A reversal requires opposite significant directions in exact two-sided McNemar
tests at 0.05 divided by the displayed family size in each release. The original
102-column comparison is primary. Collapsing duplicates changes the estimand.

The general solver gives [42,762, 42,784] forced rows for ImageNet. For this
pair the identity row mapping already verifies. Therefore it suffices to ask
which rows are fixed under every self-correspondence of the first table.
For each tied group of model histograms, sort the class descriptors across the
models in that group at each row. Any valid correspondence can only permute
those descriptors, preserving their sorted list. Class sizes alone give 42,712
singleton signatures. Using the multiset of anchor colors in each class gives
42,784, exactly the upper bound. The other 7,216 rows have literal twins.
This extra refinement is in the research replay. The CLI conservatively returns
the original interval. For the CIFAR-10 5592 and ModelPicker pair both CLI
bounds equal 9,004 out of 10,000.

## Run on your files

Use a UTF-8 CSV with one header row of unique nonempty model names and one
row per example. Omit labels and IDs. Codes are nonnegative decimal integers
up to 2,147,483,647 with at most ten digits. Limit each file to 50,000 rows,
128 models and 80,000,000 bytes. Headers are bound by the file hashes and
ignored when seeking the alignment. Keep witnesses private if matching rows
across releases is sensitive. Use a fresh proof path.

```sh
reprocheck table-match --left examples/match-left.csv --right examples/match-right.csv --proof witness.json
reprocheck table-verify --left examples/match-left.csv --right examples/match-right.csv --proof witness.json
```

The first command returns JSON with status `equivalent`, `distinct` or
`unresolved`. Only the first writes a witness. The verifier returns
`verified` on success and exits 2 on malformed or mismatched inputs.
All witness indices are zero-based from left to right.

## Replay the research from the source directory

Tested with Python 3.12, NumPy 2.5.2 and SciPy 1.18.0. The data step uses
curl and checks byte counts and Git blob hashes. Identical Git objects can
be reused. No external program from a dataset is executed. The archive omits
raw arrays and image-level row permutations. Keep protocol files unchanged.

```sh
for p in lineage shape protocol
do
  python3 -B benchmarks/codebook/sources.py --raw inputs/tables --plan "$p" --fetch
done
for s in compare stress multiplicity
do
  python3 -B benchmarks/codebook/"$s".py --raw inputs/tables
done
python3 -B benchmarks/codebook/cli_check.py --raw inputs/tables --app "$(command -v reprocheck)"
```

The three analyses compare regenerated JSON byte for byte with the saved
results. The installed check converts the two natural pairs into temporary
CSVs with unrelated headers, verifies both proofs and rejects a duplicated
row in each. See the [earlier study](../reassessment/README.md) for separate
checks of label alignment, exact tests and minimal evidence.
