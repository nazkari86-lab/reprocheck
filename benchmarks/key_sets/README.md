# Certifying an ordered prefix with partial answer keys

This is an engineering record for ReproCheck 0.43.0. A published ranking can
be checked without naming every corrected label. How much does the proof
itself say about those labels? The examples separate three questions.

1. Does the same ordered top k, including every tie at the cutoff, follow
   for **every** permitted key?
2. How many labels have only one permitted value? How does this change after
   opening one answer or combining descriptions of the same data?
3. How well does a simple vote using the model responses predict the reference?

In the 4070 CIFAR-10H example the local two-item method leaves 2^51 whole keys
and fixes no single label. Opening one previously unknown answer fixes at
most one other. Yet voting with the published choices gets an expected 50
of 54 reference answers, compared with 33 using only the response panel,
the changed item list and old keys. An exact rank guarantee is compatible
with highly predictable answers.

## Contract

A panel lists models in order, the class count, the unedited hit totals
(`fixed`) and one row per edited item. Each row is
`[string ID, old class, [model responses in order]]`. Classes are numbered
from zero. A response of -1 always misses. Each new class must differ from
the old class. Every changed row is scored using a single common answer.
These assumptions apply to this classification experiment only.

An options file contains a partition of those IDs into blocks. Each block
lists distinct complete alternatives in its own item order. Select one
alternative per block. Different blocks can be chosen independently.
For example, two options (0,1) and (1,0) for two questions forbid (0,0).
Replacing that block by two independent domains can turn a guaranteed tie
into two possible strict winners. See the three key examples in the source
directory.

The publisher knows the reference. The reader trusts the input panel and
the assertion that the reference is permitted. The reader can check the
order conditional on these facts. A digest binds the panel bytes, options
bytes and cutoff. It does not certify the provenance of these inputs, the
correctness of a key or membership of a hidden reference. The full research
package contains the references. The standalone review archive contains
one view. Even a single view can strongly constrain likely answers.

## Verification and design

Each strict comparison needs a score difference of at least one. For a tie,
both directed differences must be nonnegative. Use a first completion to
propose the order. The smallest attainable difference for a model pair is
its unedited difference plus the sum of the minimum block differences.
Choosing a minimizing alternative in every block attains the sum. This
proves necessity as well as sufficiency for each comparison. Different
comparisons may have different worst cases. The CLI uses adjacent groups,
ties and the final group against all outsiders. A failure supplies two
feasible option-index lists yielding different prefixes. The independent
[reader](reader.py) checks every required comparison directly. The number
of whole keys is the product of the block sizes measured in alternatives.

The [local protocol](protocol.json) was committed as 9f977f3. It defines
three ways of describing the reference. Minimize the number of edited
coordinates whose values are logically fixed.

* **open** gives a single class or every non-original class per item.
* **pairs** gives one class or a pair of classes per item. A larger
  independent domain containing the reference can be reduced to the
  reference plus any one alternative without increasing the fixed count
  or losing the guarantee. This proves optimality for the fixed count
  across independent domains. It gives no maximum on the number of keys.
* **joint** gives the reference and one other complete key. Maximizing
  their Hamming distance minimizes fixed coordinates in this family.
  Two alternatives can only encode one binary choice.

For each comparison let s be its margin at the reference minus the required
threshold. Each alternative has a vector of losses, the reference contribution
minus the alternative contribution. For joint use signed losses. For pairs
use their positive parts because an item can stay at its reference choice.
For open take the componentwise maximum over all allowable classes including
the reference. Choose at most one change per item and keep the total loss
at most s in every coordinate. These inequalities express exactly the
corresponding guarantee. [Design](design.py) proposes solutions using SciPy.

For a positive integer D and nonnegative integer comparison weights w,
the number of varied rows is bounded above by

```text
floor((w · s + sum_i max(0, D - min_v w · loss(i,v))) / D)
```

Each selected row earns D, covered by its weighted loss plus the indicated
nonnegative term. The sum of weighted losses is at most w · s. A row with
no alternative contributes zero. [Verification](verify.py) recomputes the
losses and checks the bound and an attaining certificate using integer
arithmetic without the optimizer. All 54 primary cases close at this bound.

## Fixed counts and checks

[Results](results.json) include the old and corrected orders, ties, bounds,
witnesses and whole-key counts for each cutoff. The last column is the
earlier [independent binary grade](../rekey/README.md) cost on the same
corrected prefix. Its unit is one model-item grade. The three middle
columns count fixed **item labels**. The units cannot be subtracted to
estimate time or labor saved. For Redux the archived original order includes
the 33 flagged items later excluded. The previous rekey experiment also
reports a version excluding them under the old key.

| Panel | k | Open | Pairs | Joint | Independent grades |
|---|---:|---:|---:|---:|---:|
| human-4070 | 1 | 0 | 0 | 0 | 0 |
| human-4070 | 5 | 16 | 3 | 0 | 58 |
| human-4070 | 10 | 29 | 13 | 0 | 141 |
| human-5592 | 1 | 0 | 0 | 0 | 0 |
| human-5592 | 5 | 0 | 0 | 0 | 7 |
| human-5592 | 10 | 15 | 7 | 0 | 67 |
| cleanlab-4070 | 1 | 0 | 0 | 0 | 0 |
| cleanlab-4070 | 5 | 2 | 0 | 0 | 12 |
| cleanlab-4070 | 10 | 9 | 2 | 0 | 36 |
| cleanlab-5592 | 1 | 0 | 0 | 0 | 0 |
| cleanlab-5592 | 5 | 0 | 0 | 0 | 0 |
| cleanlab-5592 | 10 | 0 | 0 | 0 | 12 |
| mnist | 1 | 0 | 0 | 0 | 3 |
| mnist | 5 | 0 | 0 | 0 | 3 |
| mnist | 10 | 1 | 0 | 0 | 15 |
| redux | 1 | 5 | 2 | 0 | 54 |
| redux | 5 | 12 | 7 | 2 | 198 |
| redux | 10 | 13 | 7 | 2 | 343 |

At the primary cutoff of five, pairs improves over open on three panels,
and joint improves over pairs on two. Three panels already have zero
fixed labels with open. Only Redux changes its top five. A separate native
GPT agent computed the twelve primary CIFAR fixed counts from the public
data without seeing these outputs. That is a computational cross-check.
No human expert or new independent cohort participated.

## Follow-up experiments on the same six panels

The following diagnostics were added after inspecting the main results.
The local Git sequence records their order. No external registration or
unseen test set is claimed.

**Small blocks.** The [switch plan](switches.plan.json) in 4337974 allows
independent two-state blocks changing one or two items each. A block costs
the positive part of the sum of its signed losses. Each item can appear in
at most one selected block. Optimize (n+1) times covered items plus selected
blocks for n edited items. One extra covered item outweighs any change in
the number of blocks. The [record](switches.json) includes nonnegative
integer prices on items and comparison budgets. For each possible block
the sum of its item charges plus its weighted losses covers its objective
times the scale. Summing gives an upper bound because each item is used at
most once. The checker prices all 217,522 single and double changes,
including choices compressed during search. The bound is attained in
all six cases. The three-vector Redux example also attains zero fixed
coordinates. Its existence demonstrates why the two-vector bound of two
does not extend to every possible description.

**One more answer.** The [plan](one.plan.json) in 785cc25 and
[diagnostic](one.json) consider every initially ambiguous item, both at
its reference answer and across all its permitted values. Restrict only
that block and recount the newly constant coordinates, excluding the
queried one. The two maxima coincide in all 25 published examples. A
linked pair can settle at most one extra item. A single global choice can
settle almost all of them.

| Panel | Edits | Linked fixed | Binary blocks | Extra after one, linked | Extra after one, joint |
|---|---:|---:|---:|---:|---:|
| human-4070 | 54 | 0 | 51 | 1 | 53 |
| human-5592 | 54 | 0 | 54 | 0 | 53 |
| cleanlab-4070 | 18 | 0 | 18 | 0 | 17 |
| cleanlab-5592 | 18 | 0 | 18 | 0 | 17 |
| mnist | 10 | 0 | 10 | 0 | 9 |
| redux | 73 | 3 | 66 | 1 | 70 |

**Combining releases.** The [plan](composition.plan.json) in afd755d
covers every nonempty subset of the saved top-five descriptions per panel.
Among [106 combinations](composition.json), 40 combine exactly two views.
Seventeen of those 40 leave one possible complete vector. Joint and linked
together do this in all six panels. On human-4070 each alone fixes zero
coordinates. The same reference has to satisfy both publications.
[Comparison](compare.py) uses only public inputs and supports a collection
with one partition coarser than all others. Each option in that partition
must project into every contained block. Remaining choices across these
coarse blocks are independent. Crossing partitions without such a view
are rejected. The result describes these particular saved publications.
The maximum Hamming distance solution need not be unique.

**Prediction control.** [Plan](votes.plan.json) at 311d037, public choice
[hashes](proposals.json) at d72a475, then [scores](votes.json). For each
allowed option sum the number of matching model responses across that
block. Keep the options with the greatest sum. Break ties uniformly.
[Votes](votes.py) uses exact fractions to evaluate the expected item matches
and the probability of the entire reference under that rule. The unrestricted
baseline knows which items changed and their old keys. The uniform
baseline is given the same linked options as the final column. All rows
include any already fixed labels. Predictions are invariant to reversing
item, block and option order. The public-only stage uses no reference file.

| Panel | Edits | Vote with no view | Uniform linked | Vote with linked |
|---|---:|---:|---:|---:|
| human-4070 | 54 | 33 | 27 | 50 |
| human-5592 | 54 | 34 | 27 | 50 |
| cleanlab-4070 | 18 | 11 | 9 | 17 |
| cleanlab-5592 | 18 | 12 | 9 | 17 |
| mnist | 10 | 8 | 5 | 8.5 |
| redux | 73 | 178/3 | 38 | 135/2 |

Voting selected the reference uniquely in each archived two-vector view.
None of the six linked examples gave an entirely correct vector by this
rule. The alternatives were chosen with access to the reference, and many
can be implausible. Model columns, labels and examples are shared across
conditions. World counts are purely logical. Predictability depends on
the construction and available information. These experiments provide no
guarantee of confidentiality, independent sampling or real deployment.

## Data and provenance

* [DS3Lab](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets) provides 80 response columns each in 4070 and 5592
  on the same 10,000 CIFAR-10 test items. [CIFAR-10H](https://github.com/jcpeterson/cifar-10h/tree/389f22d9d300ec71a4c44735d46f550c94b957ab)
  supplies counts for a strict majority rule, yielding 54 replacements.
  [Prior input checks](../certificate_cost/README.md) include index alignment
  and its limitations. Equal labels alone cannot exclude within-class swaps.
* [Northcutt et al.](https://arxiv.org/abs/2103.14749) and the [Cleanlab
  archive](https://github.com/cleanlab/label-errors/tree/6d5d6b31a13216290afc40e5c6319399c4d15c06/mturk)
  supply candidate corrections and votes. See [license](LICENSE-Cleanlab.txt).
  The derived edit sets use a strict majority of **all** responses for the
  proposed label. Other responses count in the denominator. The original
  label arrays match at all 10,000 positions per dataset and all 275 CIFAR
  and 100 MNIST records match the old label at their index. An initial
  check assumed every candidate differed from the old class. Thirteen MNIST
  records repeat it. All thirteen fail the majority threshold. The parser
  now validates that fact. The rule and inclusion policy were unchanged.
* [CVDF MNIST](https://github.com/cvdfoundation/mnist) supplies images and
  training and test labels. Twenty dependent nearest-neighbor settings use
  the 60,000 training examples, all 10,000 test images, four prespecified
  feature maps and five neighborhood sizes. [Digit generation](digits.py)
  reads no test labels. The integer expression for squared distances is
  bounded below 2^24. Eleven rows per map were checked in integer arithmetic.
  All 200,000 predictions reproduced the [stored digest](digits.sha256).
  The digest and nine [file hashes](sources.lock.json) were committed in
  6af8ce1 before deriving the study outcomes.
* [MMLU-Redux 2.0](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0)
  by [Gema et al.](https://aclanthology.org/2025.naacl-long.262/) supplies
  the annotations under CC BY 4.0. The derived labels use the primary
  parsing rule of [the rekey study](../rekey/README.md). Of 5,653 matched
  questions with 42 target Stanford HELM columns, 73 have one usable
  replacement and 33 additional flagged questions are dropped. Predictions
  and alignment follow [the earlier audit](../key_audit/README.md).
  These are historical columns and external annotation policies. No
  expert adjudicated the selected keys for this project.

Related work includes [categorical explanations](https://arxiv.org/abs/2304.14760),
[sorting under uncertainty](https://arxiv.org/abs/2012.09475) and
[composition of releases](https://arxiv.org/abs/0803.0032).
The object measured here is a corrected, tie-aware leaderboard conditional
on explicit alternatives. These links do not establish priority or novelty.

## Replay

Use the extracted source directory as the working directory. For a Git
checkout replace ../keys-example with the directory exported by study and
switches. A minimal proof check works with Python 3.11+ and no installed
packages. The first script also checks the internal data without --folder.

```sh
K=benchmarks/key_sets
P=../keys-example/human-4070
python3 -B -S "$K/verify.py" --folder ../keys-example
python3 -B -S "$K/compose.py" --folder ../keys-example
python3 -B -S "$K/votes.py" --folder ../keys-example --public-only
python3 -B -S "$K/votes.py" --folder ../keys-example
python3 -I -B -S "$K/reader.py" --panel "$P/panel.json" --options "$P/linked.json" --top 5 --sha256 bba825f6c0789d49f88f7dc399b03593a0778ae2b1a3aad70e0fcb1c1a160879
python3 -B -S "$K/compare.py" --panel "$P/panel.json" --views "$P/linked.json" "$P/joint.json"
```

With the installed CLI, check all 25 views, combined publications, malformed
inputs and the tie example. To generate a new single-method proof, use
design.py with a reference JSON object whose labels list is in panel order.
The output path must be new.

```sh
python3 -B -S "$K/challenge.py" --folder ../keys-example --app "$(command -v reprocheck)"
reprocheck order-keys --panel "$P/panel.json" --options "$P/linked.json" --top 5
python3 -B "$K/design.py" --panel "$P/panel.json" --reference "$P/reference.json" --top 5 --mode pairs --out /tmp/rc-pairs.json
```

For the full numerical replay use Python 3.12 with the versions below,
curl and fresh cache paths. The MMLU acquisition downloads 9,064 files.
Skip acquisition if using pinned caches. Solver witnesses can vary across
versions. Use the integer checker to assess stored witnesses independently.

```sh
python3 -m pip install numpy==2.5.2 scipy==1.18.0 threadpoolctl==3.6.0 pyarrow==25.0.0 httpx==0.28.1
D=$(mktemp -d)
K=benchmarks/key_sets
python3 -B "$K/fetch.py" --raw "$D/raw" --download
python3 -B benchmarks/certificate_cost/acquire.py --raw "$D/cifar" --fetch
python3 -B benchmarks/key_audit/acquire.py --raw "$D/mmlu"
python3 -B "$K/digits.py" --raw "$D/raw" --out "$D/predictions.bin"
python3 -B "$K/panels.py" --raw "$D/raw" --pred "$D/predictions.bin" --cifar "$D/cifar" --mmlu "$D/mmlu"
python3 -B "$K/study.py" --export "$D/public"
python3 -B "$K/switches.py" --export "$D/public"
python3 -B -S "$K/verify.py" --folder "$D/public"
python3 -B -S "$K/compose.py" --folder "$D/public"
python3 -B -S "$K/votes.py" --folder "$D/public"
```
