# How many paired outcomes does a reviewer need?

This is an engineering record for ReproCheck 0.31.0. The unit of cost is one
disclosed pair of binary correctness scores on a shared item. A holder who
sees the full data selects rows. A reviewer knows the exact number of items
and both exact correct counts and trusts a separate commitment. The question
is whether **every** completion of those rows gives the same two-sided exact
conditional McNemar decision. Knowing one more trustworthy joint count would
instead determine the table immediately.

## Replay

From the repository root with Python 3.12 and Node.js 22 or newer, run

```sh
python3 -m venv .env-replay
. .env-replay/bin/activate
python -m pip install -e . pyarrow==25.0.0 scipy==1.18.0
D=benchmarks/paired_disclosure
python "$D/fetch.py"
curl -fL https://www.timeseriesclassification.com/results/HC2/FullMultivariateResults.zip -o HC2.zip
python "$D/replay.py" --hc2 HC2.zip --node --raw outputs/paired-raw --fetch
```

`fetch.py` verifies the bundled matrices and fetches only absent files.
The second archive is 262,620,857 bytes. It stays outside this distribution.
Omit `--raw outputs/paired-raw --fetch` to skip the later scoring follow-up.
Supply a local directory with `gsm8k.parquet` and `lsat.parquet` instead of
using `--fetch` for a fully offline replay with the original data.
The replay checks the archive hash, all 234 selected file hashes, the
independent small-table oracles and every recomputed result file against
the checked-in bytes. Run without `--node` to omit the second verifier.
Keep Python assertions enabled. No code from a dataset is executed.
Random salts change each issued proof. The nine aggregate and per-case
result files are deterministic on the evaluated environment.

## Evidence and scope

- The primary selection and thresholds were saved in [protocol.json](protocol.json)
  at local commit `e0aabf6` before evaluation. The second publisher and split
  were fixed separately in [replication.json](replication.json) at `35523c0`.
  These are local records with no third-party timestamp or external registration.
- [Meera Desai and coauthors, What AI Benchmarks Actually Measure](https://huggingface.co/datasets/madesai/what-ai-benchmarks-actually-measure/tree/312b2fc765628cadbdc6117afee77f76803f2ba1)
  supply the eight unchanged score matrices and one aggregate table in
  `sources/` under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The [file hashes](sources.lock.json) fix the inputs. CSV examples keep two
  columns, sort by item key and replace identifiers with sequential labels.
  BoolQ uses Llama-3.3-70B-Instruct and o1-mini_2024-09-12. GSM8K uses
  Mixtral-8x7B-Instruct-v0.1 and meta-llama_Llama-2-70b-chat-hf.
  Both demonstrations were chosen **after** looking at the results.
- [The HC2 multivariate release](https://www.timeseriesclassification.com/HC2.php)
  contributes the official default test predictions for nine classifiers on
  26 datasets. The [format](https://www.timeseriesclassification.com/resultsFile.php)
  uses the first field on line 3 for accuracy and the next rows for true and
  predicted labels. Matching uses test positions and equal ordered label sequences.
  Swaps within a label cannot be ruled out. See the [input lock](hc2.lock.json).
- We analyzed existing scores. Neither the comparisons nor the reported
  significance decisions are attributed to the source authors. No models were
  rerun. Missing scores cannot on their own establish an error or explain its cause.
  The experiment does not validate ReproCheck's separate claims-extraction system.

## Results at alpha 0.05

| Quantity | Language models | HC2 |
|---|---:|---:|
| Candidate pairs | 10,921 | 936 |
| Complete matched pairs | 3,717 | 936 |
| Resolved from totals | 2,931 | 693 |
| Needed rows | 786 | 243 |
| Of those, rejected with full data | 237 | 82 |
| Tasks contributing to cost | 8 | 20 |
| Minimal row fraction | 4.33% | 6.34% |
| Random prefix | 42.86% | 46.83% |
| Gain over random, percentage points | 38.53 | 40.49 |
| Gain over stronger exploratory ordering, points | 3.47 | 4.40 |

The denominators for cost exclude pairs already settled by the totals.
Fractions are averaged within each task, then equally over eligible tasks.
Six HC2 tasks had no ambiguous pairs. The eight fixed SHA-256 permutations
are independent of scores. In each order we stop at the first decisive prefix.
Using the full data always costs 100%. The specified 25 percentage point
advantage over random inspection was met separately for both collections.
At alpha 0.01 the corresponding gains were 38.07 and 34.38 points.
Comparisons share models and tasks. They are dependent descriptive cases.
There is no claim of population-level superiority or family-wise error control.

A harder post-hoc comparator prioritizes the rarer outcome of one model,
using the same permutations within each group. We grant it whichever model's
ordering has the lower eight-seed average for that pair, even though deciding
which to use would itself take information. Its cost is 7.80% and 10.74%.
The larger random-order gain should always be interpreted alongside this result.

Among 236 complete language-model columns, 176 matched a same-name published
aggregate to absolute tolerance 1e-9. The other 60 lacked such a value. All
234 HC2 columns matched their reported accuracy. Neither check verifies scoring
against the original questions or guarantees independence of observations.

[Language model summary](results/llm/summary.json) · [HC2 summary](results/hc2/summary.json) ·
[Per-pair LLM data](results/llm/pairs.json) · [Per-pair HC2 data](results/hc2/pairs.json)

## Argument and verifier

Let N be test size, a and b be counts correct and z the unknown count correct
on both. In the order 00, 01, 10, 11 the full table is
`(N-a-b+z, b-z, a-z, z)`. A 1 means correct. If visible counts are u, the
attainable integer values are precisely

```text
L = max(u11, a+b-N+u00) <= z <= H = min(a-u10, b-u01).
```

Necessity follows by comparing cells. Sufficiency follows by placing the
remaining nonnegative cell counts in the unopened positions in any order.
An empty interval contradicts the totals. Put s = min(a,b)-z and d = |a-b|.
With no discordance p is 1. Otherwise p is twice the lower binomial tail
through s out of 2s+d trials at probability 1/2, capped at 1.
When d ≤ 1 the value is always 1. For d ≥ 2, adding two Bernoulli trials
and collecting the boundary terms gives

```text
p(s+1)-p(s) = (d-1)/(2(s+1)) * Pr[Binomial(2s+d, 1/2)=s] > 0.
```

Thus the smallest p is attained at H, the largest at L. Python uses exact
fractions, binary search and a direct or complementary binomial sum. The
threshold T is the first admissible z rejecting at p ≤ alpha before any
openings, or one beyond the maximum when rejection is impossible.

* Rejection is forced exactly when L ≥ T. Reveal T instances of 11 or
  N-a-b+T instances of 00, whichever is cheaper.
* Non-rejection is forced exactly when H < T. Reveal b-T+1 instances of 01
  or a-T+1 instances of 10, whichever is cheaper.

In each case one of the two bounds must hold on its own, and both single-cell
choices exist in a full table giving that decision. Mixing cells cannot do
better. A decisive margin costs zero. Non-rejection leaves equivalence unresolved.
This minimum applies only to deductions from counts and opened paired cells.
A selected index carries no additional logical information in this model.

The commitment hashes each zero-based position (four bytes, big endian),
one byte of outcome code 2A+B and an independent 16-byte salt after the
byte 0. Parent hashes take byte 1 followed by left and right children. An
unpaired last node is carried unchanged. Siblings are supplied level by
level in ascending opened-index order. SHA-256 binds the rows to a root.
Anchor hashes use UTF-8 compact sorted-key JSON with an empty certificate_sha256.

A separate trusted channel must establish the anchor, including **exact
totals, context, test size, alpha and root**. An attacker able to replace both
files and the trusted digest can create a different valid example. The proof
cannot establish honest collection, correct labels, absence of duplicates,
or agreement of the unopened rows with the stated totals. Where predictions
are available, `compare --left A.csv --right B.csv --reports A.md B.md`
links both full accuracy audits. Supply `--context` and a fresh `--output-dir`,
then pass `--audits audit-a.json audit-b.json` with the anchor and witness
to `verify-comparison`. A reporter may sign the anchor separately. The browser
only checks the paired proof and the supplied digest. This is not a
zero-knowledge proof or a differential privacy guarantee.

## Verification and negative results

- [check_small.py](check_small.py) enumerated 1,819 tables and 251,938 sets
  of openings across the two thresholds through N=12. All decisions, bounds
  and minima matched direct enumeration. Each full-data comparison also matched
  SciPy's two-sided binomial test, including a separate rule for zero discordance.
  Each nonempty minimum lost decisiveness after one fewer opening.
- [roundtrip.py](roundtrip.py) issued and checked 4,653 proofs. One substituted
  outcome was rejected in every one of the 1,029 nonempty cases.
  [The JavaScript verifier](reviewer/check.js) computes integer binomial sums
  and uses the maximum possible endpoint movement with one fewer row instead
  of searching for T. It agreed on 4,653 decisions and rejected 1,045 invalid
  inputs, including those 1,029 substitutions. These are two implementations
  developed in the same project, not an external replication by another lab.
- [Authenticated disclosure](results/authentication.json) saves visible
  outcomes. None of the nonempty JSON proofs was smaller than an unauthenticated
  two-bit-per-item vector with known order. For nonempty proofs, compact JSON
  excluding the anchor had median sizes of 4,880 and 1,806 bytes, compared with
  250 and 52 bytes for the respective packed vectors. No review-time saving
  or user benefit has been measured.

## Missing scores, exploratory

[sensitivity.py](sensitivity.py) separately analyzes all 7,204 incomplete
language-model pairs excluded from the primary experiment. No exact totals are
assumed. A single missing outcome allows either a tie or one direction of
discordance. A fully missing pair permits both directions or a tie.
Within one direction a further favourable discordance weakly decreases
the doubled smaller tail, and an opposing one weakly increases it until a tie.
This follows by conditioning the binomial sum on its final trial.
Consequently one of the two most directional feasible completions attains the
minimum p. The closest attainable discordant counts attain the maximum.
An attainable tie gives p=1. The endpoints matched all completions of 7,380
partially observed inputs through four items.

At alpha 0.05, 4,717 pairs rejected under every completion, 886 never
rejected and 1,601 admitted both decisions. Of the last group, 57 rejected
after simply deleting incomplete items. These are sensitivity calculations
conditional on a binary target, not evidence of 57 erroneous published claims.
[Summary](results/sensitivity.json) · [Pair records](results/unscored.json).
Record fields are model A, model B, known A-only, known B-only, possible
A-only, possible B-only, both missing, robust decision, deletion rejection.

## Why identical parsed integers received different scores

This exploratory analysis followed inspection of the score matrices and
missingness. The narrow [alternative scoring rule](format_check.json) was
saved locally in `1806f70` after seeing variations in target label formats
and before counting equivalent responses. It is limited to unsigned ASCII
integers with conventional thousands separators, no leading zeros except 0,
no whitespace adjustment and no rounding. A published zero changes to one
only if the parsed answer and target differ but removing permitted commas
makes them identical. All original scores are preserved.

We aligned every score with raw rows by model and item ID using the pinned
[GSM8K](https://huggingface.co/datasets/madesai/what-ai-benchmarks-actually-measure/tree/312b2fc765628cadbdc6117afee77f76803f2ba1/data/gsm8k)
and [LSAT](https://huggingface.co/datasets/madesai/what-ai-benchmarks-actually-measure/tree/312b2fc765628cadbdc6117afee77f76803f2ba1/data/lsat)
tables by Desai et al., under the same CC BY 4.0 terms. All 52,912 GSM8K
and 23,511 LSAT observed rows aligned. Three of the 57 deletion-sensitive
pairs used the same 88 absent GSM8K records in one model column. The other
54 involved null scores in existing LSAT records and just three incomplete
model columns. The 57 cases do not represent independent incidents.

The rule affects 240 zeros in 41 model columns across 10 GSM8K items.
Of the 1,326 complete model pairs, 11 crossed the 0.05 decision threshold
(eight newly rejected, three ceased to reject), eight changed the sign of
the accuracy gap (four strict reversals and four tie transitions), and 133 changed
their minimum disclosure cost. Pair counts can overlap. Each test was
recomputed against SciPy. In one example Llama-3.3-70B-Instruct versus
claude-sonnet-4-5-20250929 moved from 23 versus 35 unilateral successes
to 16 versus 37. The two-sided p moved from 0.148006 to 0.005486.

A further post-hoc control groups all non-null cleaned responses by item
and exact parsed string. Ten groups have both 0 and 1 scores. They contain
the same 240 zeros and 24 ones. On item id7722, 38 of 41 identical parsed
answers of 5600 have score 0 with label 5,600. Three have score 1 with label
5600. The full label agrees within each item. This concerns the released
parsed string. Raw completions, prompts or scoring instructions may differ.
There is no claim of publisher error or a newly established model ranking.
The [row evidence and changed pairs](results/format_check.json) are derived
from the above release. The demo's same-answer.csv retains only item, model,
cleaned integer, short label and original score in these ten groups.

## Offline reader

In a fresh directory, create a BoolQ bundle with the installed CLI, then
build the local reader from the source tree. It does not contact a server.
The smoke check requires Playwright with Chromium installed.

```sh
OUT=outputs/paired-demo
CSV=src/reprocheck/demo_data/paired-boolq.csv
reprocheck compare --scores "$CSV" --context "BoolQ · Llama-3.3-70B-Instruct / o1-mini_2024-09-12" --output-dir "$OUT/boolq"
cp "$CSV" "$OUT/boolq/scores.csv"
python benchmarks/paired_disclosure/make_demo.py "$OUT"
python benchmarks/paired_disclosure/reviewer/smoke.py "$OUT"
```

## Attribution of work

Codex (GPT-6) proposed and implemented this extension, designed its experiments,
ran the checks and drafted these technical notes with AI assistance. The native
review sessions `/root/prior` and `/root/proof` (GPT-6.1-sol) examined related
work and the finite argument. `/root/data` (native GPT) located the HC2 source.
For the integer follow-up, `/root/proof` also reran the analysis using only
the input tables, the recorded rule and `reprocheck/.venv/bin/python -` with
PyArrow, integer formatting round trips and direct rational binomial sums.
It confirmed the 240 hits and all aggregate decision and direction counts.
This lane did not check the cost changes or the other tasks.
The coordinator verified the sources, data and integrated checks. This log
does not establish a student's independent contribution. These are development
materials, not an entry, abstract, research plan or poster for a fair.
