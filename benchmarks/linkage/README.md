# Lost image IDs and paired model comparisons

## What is being measured

Two predictors were evaluated on the same images. Each prediction row has
an original class but no filename. A second file contains revised sets of
acceptable labels for those images, identified by filename. We know the
original class associated with each filename. We ask which pairwise orders
hold for **every** one-to-one matching within each class.

This models loss of a particular link, conditional on correct group membership,
paired prediction rows, aligned class vocabularies, complete coverage and the
supplied revised sets. It is intentionally more conservative than relying on
the [nominal order diagnostic](../reassessment/README.md). There is no claim
that actual files were shuffled. Each bound concerns a difference in hits,
without a probability distribution over matchings or a significance test.

## Sources and chronology

The [protocol](protocol.json) was committed locally at `03199f8` before
computing these bounds. The inputs and results for one nominal matching had
already been seen. This is a new question on previously used data. The
[recovery extension](recovery.json) was logged at `493d5d6` after the six
control intervals were known and before computing the class recovery curves.
These commits are local records, without an independent timestamp.

- [ModelSelector](https://github.com/RobustML-Lab/model-selector/tree/6aa57e5750153bccb04c9e96946b726d14f5d3f1/resources/datasets/imagenet)
  supplies 102 prediction columns and an original class for each of 50,000 rows.
- [DS3Lab](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets/imagenet)
  supplies the [comparison version](../codebook/README.md). The aligned columns
  agree except for the numbering of column 59.
- [TensorFlow validation metadata](https://github.com/tensorflow/models/tree/f87a58cd96d45de73c9a8330a06b2ab56749a7fa/research/slim/datasets)
  maps each filename to one of 1,000 original classes. Each has 50 rows.
- [Google ReaL](https://github.com/google-research/reassessed-imagenet/tree/bcd006fe12e929f055e0ec7fe39dbf4d64a6881a)
  supplies accepted label sets. An empty set drops the image for both models.
  Thus 3,163 images are excluded at every matching, leaving 46,837.
- [ImageNet-X](https://github.com/facebookresearch/imagenetx/tree/df7fd54e8379f916b8fca793069a011ead0164bb/model_predictions/base)
  supplies four controls with explicit filenames. We can hide and then
  restore these links without guessing the correct matching.

## Main result

| Panel | Pairs | Strict order from separate ranges | Strict order from shared matching | Either can lead | Always tied |
|---|---:|---:|---:|---:|---:|
| All ModelSelector columns | 5,151 | 774 | 1,622 | 3,519 | 10 |
| One column per distinct response vector | 4,186 | 613 | 1,299 | 2,887 | 0 |
| Column 59 versus its 101 peers in ModelSelector | 101 | 11 | 20 | 81 | 0 |
| Column 59 versus those peers in DS3Lab | 101 | 101 | 101 | 0 | 0 |
| Four named controls after hiding filenames | 6 | 0 | 0 | 6 | 0 |

The last two columns use shared matching. Each panel overlaps with other
analyses. Counts within the table are dependent. The fixed primary comparison
adds 848 strict orders, or 16.46 percentage points of 5,151. Its median
interval width goes from 23,471 to 12,499 hits. [Full bounds](results/endpoints.json)
and [counts](results/summary.json) retain all outcomes.

For the first newly certified pair, ModelSelector columns 1 minus 6, the
independent difference interval is [−21,931, 1,618]. The shared interval
is [−15,315, −1,617]. Column 6 leads by at least 1,617 correct answers.
For columns 1 minus 4 the sharp interval [−10,471, 2,272] admits both strict
orders. The nominal difference of −5,209 cannot settle the order without
further assumptions. For column 59 in ModelSelector minus column 59 in DS3Lab,
the difference is [28,393, 41,528] with nominal 37,448. This compares two
stored encodings of the same predictions. It establishes no improvement in
training, intent or model weights.

## Why the endpoints are exact

For prediction row i and revised set j in one block form
`C[i,j] = 1{A[i] in S[j]} − 1{B[i] in S[j]}`. Both terms use the same j.
Every allowed matching is a permutation of the columns. The minimum cost
of a perfect assignment is the lower endpoint. Negating the costs, minimizing
and negating again gives the upper endpoint. Blocks have no shared constraints,
so their attaining permutations can be concatenated. Different pairs can
require incompatible permutations. These intervals cannot be assembled into
a single ranking by picking everyone's favorite endpoints.

For a minimum, row prices u and label prices v with `u[i]+v[j] <= C[i,j]`
give a lower bound on every permutation by summing the inequalities. A
permutation attaining the sum of the prices proves equality. The upper
certificate applies the identical argument to −C. The verifier checks every
edge and both permutations. It uses integer arithmetic and never invokes an
optimizer. The certificates contain matching indices and prices. They are
for people with both inputs and can reveal structural information.

If many label columns give the same full cost vector b, first charge b to
every row. Assign only the k exceptional columns to distinct slots, using
the cost increments `C[i,j] − b[i]`. Every injection extends to a permutation
using the remaining copies of b. Every full matching also projects to such
an injection with the same total. The CLI lifts rectangular assignment prices
to the original square problem before verification. In a block of n rows,
forming and verifying costs takes O(n²), with O(k²n) additional time for the
rectangular Hungarian search. The proof stores three integer vectors per
endpoint. The independent square baseline uses SciPy.

A positive lower bound certifies A. A negative upper bound certifies B.
When the endpoints straddle zero strictly, both winners are attainable.
Even then a tie may be impossible. For example, a two-row block with
predictions (0,1), (0,0) and sets {0}, {1} has attainable differences −1 and
+1 only. An endpoint at zero makes a tie attainable.

Unknown linkage and assignment duality are established ideas. See
[Hall and Fienberg on inference with unknown matching](https://www.cs.cmu.edu/~rjhall/linkage.pdf)
and [D’Orazio, Di Zio and Scanu on uncertainty in categorical matching](https://www.scb.se/contentassets/ca21efb41fee47d293bbee5bf7be7fb3/statistical-matching-for-categorical-data-displaying-uncertainty-and-using-logical-constraints.pdf).
The engineering work here connects a paired, set-valued classification audit
to checkable integer witnesses and a concrete benchmark. No claim of priority.

## What to restore first

Assume one query restores every link for one class and all classes cost
the same. A class with interval [l,h] contributes h−l to the unresolved
width. Resolving it replaces both endpoints by the same number regardless
of the answers. Therefore any k queries remove at most the sum of the k
largest widths. Sorting by decreasing width attains this bound for every k.
Ties follow original class order. The shortest prefix attaining a desired
width is optimal. This argument does not cover variable costs, partial
class queries, time spent by a reviewer or earliest discovery of the winner.

The nominal order for the following controls is known from filenames.
The target is a width of at most 468 hits, one percentage point rounded down.
The [complete curves and random costs](results/recovery.json) include 99
shared random class orders. All costs count classes out of 1,000.

| Pair | Minimum for width | Median random for width | First strict lead, width first | Median random for lead | Oracle minimum for lead |
|---|---:|---:|---:|---:|---:|
| DINO / ResNet50 | 763 | 955 | 875 | 986 | 842 |
| DINO / SimCLR | 788 | 961 | 245 | 481 | 233 |
| DINO / ViT | 766 | 957 | 643 | 900 | 613 |
| ResNet50 / SimCLR | 793 | 960 | 250 | 477 | 238 |
| ResNet50 / ViT | 775 | 957 | 666 | 910 | 634 |
| SimCLR / ViT | 798 | 964 | 215 | 439 | 200 |

**The below-half target failed on all six pairs.** The oracle minimum for
the sign uses the verified answer of every class before ordering. It sorts
actual contributions to raising the lower bound or lowering the upper bound,
depending on the true sign. It is an optimistic benchmark only. The width
rule needs no privileged answers. The six controls share four predictors
and provide no general accuracy estimate for the selection rule.

## Use your own CSV

From the source directory with ReproCheck installed, choose a new proof path.

```sh
reprocheck link-bounds --rows examples/linkage.csv --proof links.json
reprocheck link-verify --rows examples/linkage.csv --proof links.json
python3 -B benchmarks/linkage/plan_links.py --rows examples/linkage.csv --proof links.json --width 0
```

UTF-8 header `block,a,b,accepted`. The first field is an opaque block
identifier. Columns a and b are paired predictions. The last field contains
one label, several labels such as `0|3`, or `-` for an excluded set. Within
a block, row order is only a nominal pairing of predictions and sets. A
verified link can go in a singleton block. Use nonnegative decimal codes
below 2³¹ with at most ten digits. All predictors and labels must share a
meaningful vocabulary. Each set may contain each code only once. At least
one set must be nonempty. Limits are 50,000 rows, 128 per block, 16 MB of
CSV and 32 MB of proof. Blocks follow first appearance and each map uses
zero-based positions within its own block. The example gives [1,2] on four
retained rows. Restoring the fruit block reduces the width to zero.

## Reproduction and checks

Use Python 3.12 with NumPy 2.5.2 and SciPy 1.18.0 for the analysis. A C++17
compiler is needed for the second implementation. The installed CLI has no
additional numerical dependency. Use the following commands from the source
directory. The acquisition step checks source bytes and pinned Git objects.
The comparison uses the previously pinned source paths, with no upstream
code execution. Images and prediction arrays are omitted from the archive.

```sh
python3 -B benchmarks/codebook/sources.py --raw inputs/base --plan linkage --fetch
for s in reference crosscheck summary recovery
do
  python3 -B benchmarks/linkage/"$s".py --raw inputs/base --selector inputs/base
done
python3 -B benchmarks/linkage/cli_check.py --raw inputs/base --selector inputs/base --app "$(command -v reprocheck)"
```

The square replay solves 5,366 intervals including the 107 individual hit
bounds against an always-wrong sentinel. The second implementation constructs
bit masks from the same pinned panels and uses rectangular assignments.
It checks dual feasibility and primal equality on each nonconstant problem
and counts constant contributions directly. Both signs over 1,000 classes
give 10,732,000 block extrema. The [small tests](../../tests/test_link_bounds.py)
enumerate all 4,096 binary three-row inputs with all four possible sets
including the empty set, plus 70 seeded cases up to seven rows. The recovery
check covers 8,704 small width requests. The installed command check generates
four 50,000-row CSVs in a temporary directory, verifies the endpoints and
rejects a repeated target and modified dual for every pair.
