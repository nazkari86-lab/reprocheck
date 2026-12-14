# Two rankings with shared corrections

Engineering record for ReproCheck 0.45.0. The Python counter accepts two
ordered prefixes of related leaderboards. The optional Rust verifier checks
whether both proofs refer to the same hidden choices. Code and measurements
were produced with AI assistance. These are software checks on public data.

## Reproduction data and design

[protocol.json](protocol.json), local commit `e8ff47c`, fixes source hashes,
splits, decisions, cutoffs, primary metric and comparison before the join or
outcome calculation. Schema samples and public source descriptions were
already visible. This is a retrospective test with a local history only.
The additional linked proof, toy example and presentation are exploratory.

- [Source snapshot](https://github.com/jsbaan/calibration-on-disagreement-data/tree/990e81cacadac5d0268160d1c02bad19d4ddb9a3)
  from Baan et al. contains 16 per-example prediction tables. The authors'
  dev and test subsets both come from original development data. SNLI uses
  two BERT runs and three RoBERTa runs. MNLI uses three RoBERTa runs.
  A run number is a seed. There are two architectures across the study.
- [ChaosNLI](https://aclanthology.org/2020.emnlp-main.734/) by Nie, Zhou
  and Bansal provides 100 human judgments on selected disputed examples.
  The two input files in that same snapshot match the original project’s
  [checksums](https://github.com/easonnie/ChaosNLI/blob/master/scripts/download_data.py).
  The loader checks the prediction authors' class conversion against every
  joined old key. The mapping script is hashed as inert text. No third-party
  code from the data repository runs. Original datasets and annotations
  retain their own terms. The [reference distribution](https://huggingface.co/datasets/earino/chaosnli)
  identifies the mirror as noncommercial. No source sentences, ballots,
  complete prediction archives or original question IDs are distributed here.

All prediction UIDs are unique within each run. The same runs within a split
have identical sets of UIDs and original labels. There is no UID overlap
between dev and test in either corpus. The 1,514 SNLI records all joined.
Of 1,599 matched MNLI records, 30 did not join either split. We keep all
19,521 prediction rows in A. Only the 3,083 matched rows appear in B.
Both tables keep the old key whenever no different class has more than
50 votes. Disagreement with the first key does not establish a labeling error.
The resulting 728 edits are rule-based decisions. No new people were recruited.

## Checks against the frozen question

A count includes every full assignment of the other two labels to all
edited rows that yields the specified ranking. Unchanged hits, old labels,
responses and the identities of edited items are given. Corrected hits,
reference labels and votes are excluded from the constraints. The question
is conditional on these same public inputs even when only A or B is shown.

The entries under A, B and both give percentages of the original space
of 2^n keys. The last column uses a different denominator, the smaller
of the counts under A and B individually. All percentages below are rounded.
[results.json](results.json) records exact integers, rank groups, input
digests, support report digests and witnesses.

| Split | Rows A / B | Edits n | Published | A % | B % | Both % | Further removed % |
|---|---:|---:|---|---:|---:|---:|---:|
| SNLI test | 4921 / 785 | 178 | full | 98.9887 | 18.6765 | 18.3185 | 1.9172 |
| MNLI test | 4907 / 789 | 210 | full | 92.6863 | 88.3087 | 83.5157 | 5.4276 |
| SNLI test | 4921 / 785 | 178 | winner | 99.6418 | 39.0094 | 38.9887 | 0.0531 |
| MNLI test | 4907 / 789 | 210 | winner | 100.0000 | 88.5321 | 88.5321 | 0 |
| SNLI dev | 4921 / 729 | 163 | full | 76.7785 | 60.3754 | 52.7497 | 12.6305 |
| MNLI dev | 4772 / 780 | 177 | full | 68.8977 | 5.9999 | 5.9999 | 0 |
| SNLI dev | 4921 / 729 | 163 | winner | 88.4584 | 99.9981 | 88.4580 | 0.000499 |
| MNLI dev | 4772 / 780 | 177 | winner | 100.0000 | 9.7508 | 9.7508 | 0 |

The primary strict inequality `AB < min(A,B)` holds for the two full test
rankings. The corresponding size changes in bits are 0.027928 and 0.080509.
Winner-only fails the two-test requirement. MNLI dev has equality at both
cutoffs. Rounding to 100% may hide a strict reduction. No actual real-data
row was forced under any release. All model-response vectors, their
dependencies, the two related views and the non-random selection of
examples matter. These are finite set sizes, with no probability model
for likely answers, confidence claim, attack success estimate or privacy
guarantee. No inference is made about unseen tasks.

The earlier [extension-radius bounds](../sealed_rank/README.md) for full
orders give the following integer intervals. They describe the ability
to complete arbitrary prescribed choices, a separate question from counting.

| Split | A | B |
|---|---:|---:|
| SNLI test | 19–20 | 6–12 |
| MNLI test | 24–24 | 17–27 |
| SNLI dev | 9–13 | 7–15 |
| MNLI dev | 15–18 | 5–9 |

Only one interval closes. Any valid center proves its lower bound.
Re-running the optimizer may return another witness on a different build.

## Exact computation

[order_overlap.py](../../src/reprocheck/order_overlap.py) uses generating
functions over score differences. Give the lowest allowed replacement
to every edited item as a base point. Changing item i adds an integer
vector d_i to the score differences relative to model zero. Store one
coefficient for each distinct reachable vector, initially one path.
The recurrence adds each current coefficient to its current cell and
the cell translated by d_i. Both choices remain distinct when the vectors
are equal. Zero vectors are removed and counted by a factor of two each.
No independence of model predictions is required.

The minimum and maximum on each axis define a safe mixed-radix code.
Every partial sum is itself a full choice with remaining items at the
base point, hence it stays inside the box. Every terminal state is
tested against the tied and strict inequalities for the two prefixes.
The backward pass sums feasible suffixes for A, B and their intersection.
For each row, summing forward path counts times valid right-branch suffix
counts gives the exact number of keys using its higher alternative. An
answer is forced only for a nonempty set with one alternative absent.
The three counters use disjoint n+1 bit fields, since every count is
bounded by 2^n.

The largest example, SNLI test, reached 651,614 distinct terminal states.
An initial prototype stopped at a four-million cumulative state limit.
The same frozen data and outcomes were retried with seven million total
and one million per layer. It used 5,856,853 cumulative states. Limits
remain 256 edits, three classes and two to eight model columns. Large
instances can exceed the budget and are rejected. In the worst case
the state space grows exponentially. No missing count was imputed.

## Public proof checks

The [native holder](../sealed_rank/src/holder.rs) builds the same one-hot
vector once. For both tables it uses the very same commitments to those
same values. Each membership proof uses its own panel transcript and fresh
proof randomness. The API never takes arbitrary blindings for new values.
Only the fixed scores may differ between panels. Both individual statements
are verified against separate expected pins, then commitment bytes are
compared. The one omitted point in each row follows from the row sum.
The original [verifier assumptions](../sealed_rank/README.md) apply.
The linkage is public by design. A separate enrollment of even the same
labels usually has fresh commitments and fails the linkage check. Failure
does not prove that the underlying answers differ.

The native run tested the original rows in temporary storage first.
For public replay the script remaps the two non-old choices to 0 and 1
in ascending order and maps the old class to 2. It sorts by normalized
response pattern and replaces IDs with sequential integers. This is a
bijection on possible keys preserving each score. Both panels are then
enrolled afresh. Verification checks the exact counts and number of forced
answers against the original run. No opening file is exported.
The example pins travel with the demo so they demonstrate internal
consistency only. For a real release authenticate both panels and pins
independently before receiving any proof. There was no external organizer,
live confidential test, cryptographic audit or third-party certification.

The two-question [example](../../examples/two-orders.json) was deliberately
selected after inspecting small cases. A permits 01 and 10. B permits 00,
10 and 11. The intersection contains only 10. The replacement proof for
B uses 00, has the same winner, and passes its own check. Pair verification
rejects this replacement. This example is separate from the measured data.

## Reproduce

From the source directory with ReproCheck installed, an available Rust
toolchain and the review package one level up, run

```sh
D=$(mktemp -d)
K=benchmarks/double_release
export CARGO_TARGET_DIR="$D/target"
cargo build --release --locked --manifest-path benchmarks/sealed_rank/Cargo.toml
cargo test --release --locked --manifest-path benchmarks/sealed_rank/Cargo.toml
app="$D/target/release/reprocheck-rank"
reprocheck order-overlap --views examples/two-orders.json
python -B "$K/certificates.py" --app "$app" --folder ../two-orders
```

For a full rejoin use the project's benchmark dependencies, including
SciPy for the previously published radius solver. Allow about 19 MB for
the pinned downloads. Keep the working folder private.

```sh
python -B -S "$K/fetch.py" "$D/raw"
python -B "$K/rebuild.py" "$D/raw" "$D/panels.json"
python -B "$K/study.py" "$D/panels.json" --export-views "$D/views"
reprocheck order-overlap --views "$D/views/MNLI_test-3.json"
python -B "$K/certificates.py" --app "$app" --folder "$D/new" --create-from "$D/panels.json"
```

Tested with Python 3.12.13, NumPy 2.5.2 and SciPy 1.18.0.
The `study.py` replay includes solver-selected witness identity. A native
GPT-6.1-sol reviewer independently reconstructed the 18 data files from
the frozen protocol. Its different implementation built a histogram
relative to the last model and matched all 24 integer counts and both
sets of scores and orders across four splits. The dataset scout was a
separate native GPT-6.1-sol session and did not score examples. These are
computational controls. The reviewer did not validate individual ballots
or the cryptography. The Python tests compare every item count with brute
force on 180 small random cases. A browser replay uses JavaScript BigInt
for the counts and the same Rust library compiled to WebAssembly for proofs.
