# ReproCheck 0.32.0 · How a grading rule affects a comparison

A grading table can disagree with itself even if every number in a summary
is recomputed correctly. This audit examines a precise contract. For a fixed
item and the same processed answer, one binary grading function must return
one grade. A rubric that considers reasoning, formatting beyond the processed
field, model-specific instructions or other hidden inputs might legitimately
give different grades. Check this premise before interpreting a flag.

## Repeat the calculations

The compact distribution contains grades.csv, the five grading fields
needed from the discovery release. The following command uses only Python
3.11+ and the standard library. Run it from the extracted package directory.

```sh
python3 -I -S source/benchmarks/grading_invariance/verify_joint.py --csv grades.csv
```

This recomputes the original and all 1,024 alternative decision vectors,
with and without Holm, using integer bitsets and binomial sums with common
denominator 2^1000. It checks each vector against the stored changes and
checks the minimum number of group grades needed to determine that vector.
It does not authenticate the original source. To check inputs and the full
three-source replay, run from the source checkout using Python 3.12.

```sh
python3 -m venv .venv-replay
. .venv-replay/bin/activate
python -m pip install -e . pyarrow==25.0.0 scipy==1.18.0 Unidecode==1.4.0
D=benchmarks/grading_invariance
python "$D/replay.py" --raw outputs/grading-inputs --fetch
python "$D/export_grades.py" --raw outputs/grading-inputs --csv outputs/grades.csv
reprocheck grade-audit --rows outputs/grades.csv --pair Llama-3.3-70B-Instruct claude-sonnet-4-5-20250929
```

Requires curl and about 272 MiB of input files. For offline reuse omit
`--fetch` and supply the local input directory. Acquisition verifies
[44 SHA-256 digests](files.lock.json) and seven [publisher LFS digests](majority.json).
The replay compares seven regenerated result files byte for byte and then
runs the standard-library check with third-party imports disabled.
The raw inputs are data only. No downloaded project code is run.

## Inputs and chronology

The discovery observation and alternative integer rule are documented in
[the original analysis](../paired_disclosure/README.md).
[The transport protocol](protocol.json) and [source list](inputs.json)
were saved at local commit 43f8725 before reading leaderboard outcomes.
One Parquet schema had been inspected. The separate [majority-vote rule](majority.json)
was saved at 7083640 before its test rows were examined. These are local
records. No external timestamp service or independent registration was used.
We knew the discovery results. This is a test on other publishers' score
tables for the same benchmark. It is not a blind replication by another lab.

| Published input | Systems | Items | Observed grades | Parsed answer groups with repeated observations | Groups receiving both grades | Equivalent integer zeros |
|---|---:|---:|---:|---:|---:|---:|
| [Desai et al.](https://huggingface.co/datasets/madesai/what-ai-benchmarks-actually-measure/tree/312b2fc765628cadbdc6117afee77f76803f2ba1/data/gsm8k) | 53 | 1,000 | 52,912 | 2,309 | 10 | 240 |
| [Open LLM Leaderboard v1](https://huggingface.co/docs/leaderboards/open_llm_leaderboard/archive) | 42 | 1,319 | 55,398 | 3,908 | 0 | 0 |
| [CoffeeGitta majority-vote release](https://huggingface.co/datasets/CoffeeGitta/difficulty-gsm8k-generations/tree/41690bf325a65cf90a1bece7ababb30de37ab981) | 7 settings | 1,319 | 9,233 | 1,446 | 0 | 84 |

A repeated group has at least two nonempty processed answers with identical
text on the same item. An equivalent integer zero is a score of zero when
an answer and reference differ only by conventional three-digit comma
grouping, without leading zeros, signs, decimal points or whitespace changes.
These are separate tests. No blank answer is treated as equal to another.
For the discovery release, 3,626 answers were unparsed. One system lacked
88 records and was excluded from pairwise comparisons only. The seven
majority-vote settings include three inference configurations of GPT-OSS-20B.

The 1,319 [OpenAI test records](https://huggingface.co/datasets/openai/gsm8k/tree/740312add88f781978c0658806c59bc2815b9866/main)
serve as external targets. Leaderboard and majority-vote rows were matched
by exact question text. For the latter we also checked a one-to-one mapping
between questions and the supplied problem identifiers and agreement of
ground truth across settings. Discovery item IDs were matched using the
full solution after the documented HELM line and suffix transformation.
All 1,000 solutions identified unique OpenAI records. All matches were checked
for uniqueness. None required fuzzy matching or a presumed row order.

## What the original scorers do

**Discovery.** The paper describes exact matching in [Table A.2](https://arxiv.org/html/2609.08812v1).
The released [data builder](https://github.com/madesai22/what-ai-benchmarks-actually-measure/blob/c8661884a67656dd50f6dbfa1b15b3784bdea065/data_acquisition/get_data.py)
uses HELM inputs. The [custom score_math implementation](https://github.com/madesai22/what-ai-benchmarks-actually-measure/blob/c8661884a67656dd50f6dbfa1b15b3784bdea065/score.py)
compares digit runs from responses to short text labels after edge punctuation
removal. Internal commas in references can survive. No commit is cryptographically
linked to the scoring runtime that produced the data. Replaying equality on
stored fields matched all 52,912 scores. Reimplementing extraction from
released response text differed on 108 processed fields and one binary score.
Forty-nine stored short labels differed from applying the public reference
transform to the matching official target. Among the 106 rows for two
negative targets, all 84 credited responses contained the expected signed
token following the answer marker. A missing minus in a stored label alone
does not establish that a wrong answer was credited.

**Leaderboard.** We selected all 42 catalogued Google, Meta-Llama,
Microsoft and Mistral releases satisfying the recorded naming rule, with
the latest chronological five-shot GSM8K file at each pinned revision.
The [reference task implementation](https://github.com/EleutherAI/lm-evaluation-harness/blob/b281b0921b636bc36ad05c0b0b0763bd6dd43463/lm_eval/tasks/gsm8k.py)
removes commas on both sides after extracting the answer token. Its replay
matched all 55,398 grades, including 17,853 unparsed answers. An intentionally
stricter control rejects only differently formatted but equivalent integer
answers. It would change 221 grades on 42 items in 35 systems, moving five
of 861 individual decisions. That intervention is artificial. The observed
source has no such zero-score examples.

**Majority vote.** We retained the published majority answer and grade,
without reselecting samples. Literal equality disagrees with 305 grades.
We cannot infer the full scoring procedure. The integer alternative changes
84 zeros across 14 items and two of 21 paired decisions. Of the 319 questions
outside the discovery subset, four account for 22 such zeros. The question
overlap analysis, alternative majority-vote decisions and sign check are
exploratory. The raw data are not redistributed. The discovery CSV is an
attributed numerical subset of Desai et al. under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
sorted by item and model with scores rendered as integers and missing
processed answers left blank. Authors of the sources did not make these
comparisons. No model was retrained or rerun.

## Which decisions can survive consistent grading?

This extension was added after the observation. Keep every score outside
the ten mixed groups fixed. Assign one binary grade to every member of each
disputed key (item, processed answer), across all models. The smallest
possible edit count is the sum over groups of the smaller grade count.
For each group one of the two grade counts must change, and assigning the
majority attains this bound independently in every group. The minimum is
24 edits here. No minority grade is assumed wrong. Accepting the equivalent
integers changes 240 grades instead.

For a single pair, two records from the same disputed group are a forced tie
under every assignment. They cannot be independently flipped to create
a discordant pair. A different disputed key is free to take either score,
or the majority score if we require a minimum edit and there is no tie.
Choices are independent across items and unconstrained keys. This reduces
the sharp pairwise bounds to the [partial-pair calculation](../paired_disclosure/README.md).
The command returns gap and p endpoints, not probabilities over grading rules.
Pairwise bounds can be computed without enumerating grading rules. A single
joint assignment need not attain the extreme for every pair.

[joint.py](joint.py) enumerates all 1,024 common assignments for the fixed
discovery data. For each, all 1,326 comparisons among 52 complete systems
are recomputed. Two-sided exact conditional McNemar probabilities are
compared as rational numbers at alpha 0.05. For the exploratory
[Holm procedure](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html)
the full family is sorted again under every assignment. At rank j starting
at 1, continue rejecting while p times (1326 − j + 1) is at most 0.05.
The adjustment addresses multiplicity within the chosen family assuming valid
individual tests. It cannot fix dependence between benchmark items, selection
of this analysis after seeing the data or incomplete coverage of other tasks.

| Quantity | Individual tests | Holm over the full family |
|---|---:|---:|
| Rejections on stored scores | 1,191 | 1,091 |
| Rejections under every consistent assignment | 1,188 | 1,082 |
| Non-rejections under every assignment | 120 | 228 |
| Decisions depending on the chosen grades | 18 | 16 |
| Specific original decisions impossible to preserve | 3 | 3 |
| Fewest / most simultaneous changes | 5 / 15 | 3 / 14 |
| Decisions changed by the 24-edit assignment | 5 | 3 |
| Decisions changed by accepting equivalent integers | 11 | 11 |
| Different attainable decision vectors | 164 | 261 |

The three unavoidable comparisons differ between columns. A change is
measured relative to the computed decision on the supplied score table,
not a retraction of any author's published inference. In 191 pairs the
observed success-count gap lies outside the attainable interval. Eight pairs
admit either direction. The result need not hold if additional scores can
change or if grading legitimately depends on other fields.

For each assignment a reviewer may ask which group grades must be known to
fix all decisions. For a subset S, split the assignments by their restriction
to S. If the corresponding class contains only one decision vector, S
suffices. All 1,024 subsets are considered in increasing size.
[clarifications.json](results/clarifications.json) stores the first minimum
mask for every assignment and score rule. The independent standard-library
checker also eliminates every smaller subset using bitsets. Query counts
range from 5 to 10 for individual tests and 6 to 10 with Holm. The cost
unit is an authoritative group grade. This is a certificate for an already
known assignment, not a guaranteed optimal order of questions to ask.

[Joint summary](results/joint.json) · [Every pair](results/joint-pairs.json) ·
[Discovery replay](results/discovery.json) · [Leaderboard replay](results/leaderboard.json) ·
[Majority vote](results/majority.json). In the difference masks, bit j means
that the decision at the j-th entry of columns changed. Column numbers index
the joint pair array. Group bit numbers are listed in the joint summary.

## Which question should the reviewer ask first?

The offline certificates use knowledge of a complete grade assignment.
The [review planner](review_order.py) sees only grades that have been
revealed so far. Its input is a table of possible decision vectors.
There are ten binary queries with unit cost. Assignments have equal
weight by design. This is an exploratory application of optimal decision
trees and [stochastic Boolean function evaluation](https://arxiv.org/abs/2208.03810)
to a vector of test decisions. No new general decision tree algorithm
or prior on human judgments is claimed.

Each state is a partial assignment. A constant vector across its completions
means stop. Otherwise a query costs one per completion, plus the totals
of its two children. Minimize that sum over unasked coordinates. Ties
go to the lowest group index. A separate minimax calculation minimizes
one plus the larger child depth. The browser recomputes the average-cost
tree directly from the vectors without using the offline certificates.
With g groups the Python solver uses 3^g states and O(g 3^g) work to
plan a single target. Its input and exhaustive path checks are bounded
to ten groups here.

For the best fixed order, charge the next question to every assignment
whose output is undetermined given the preceding set. The stronger
baseline skips a question whenever flipping it cannot change the output
under any completion. A skipped bit remains irrelevant after further
restrictions. Including its hypothetical value in the prefix therefore
does not affect the cost of later questions. Both baseline costs depend
only on the prefix set and proposed query, so a second dynamic program
minimizes their sums over permutations. Each selected order is replayed
with skipped bits kept unknown.

| Total questions over 1,024 assignments for all 1,326 pairs | Individual | Holm |
|---|---:|---:|
| Always ask all ten | 10,240 | 10,240 |
| Best fixed order with early stopping | 8,440 | 9,426 |
| Best fixed order also skipping irrelevant queries | 7,960 | 9,118 |
| Best adaptive order | 7,812 | 8,980 |
| Offline minimum certificates with foreknowledge | 7,560 | 8,713 |

All strategies that always identify the complete vector need ten queries
in the worst case. With separate tests, all 18 variable single-pair
targets tie their best fixed order in mean cost. Under Holm, only one
of the 16 variable targets benefits from adaptation on its own. For that
pair (Mistral Large and Mistral Small), the three online totals are
4,126, 4,078 and 3,942. Holm still uses the full family of 1,326 tests.
These are counts of questions, with no human timing or field study.

All ten groups share a number formatting issue. If the reviewer can
impose a common grade on all ten, there are just two assignments.
They differ in ten decisions individually and eight with Holm. One
global question suffices in either mode. This changes the admissible
set and the unit of cost. It is a reason to check for shared rules
before asking for individual adjudications.

Run the following from the extracted package root after verify_joint.py.
The [plan report](results/review.json) contains per-pair costs and exact
root choices. Each column indexes the corresponding mode's columns in
clarifications.json. The second command checks all 256 Boolean functions
on three inputs plus two vector outputs against brute force.

```sh
python3 -I -S source/benchmarks/grading_invariance/review_order.py
python3 -S source/benchmarks/grading_invariance/check_order.py
```

## Development record

Codex (GPT-6) designed, implemented, documented and ran this extension.
Native AI reviews were performed by /root/prior (GPT-6.1-sol, source tracing),
/root/data (native GPT, identification of the majority-vote release) and
/root/proof (GPT-6.1-sol, standalone numerical checks). The last ran
`reprocheck/.venv/bin/python -` with only the raw release for the joint check,
and the protocol, hashes, targets and leaderboard files for the external
check. Independent code reproduced the external replay and the joint
extrema under both decision rules. All these checks were performed within
the same project. They do not constitute external human validation or
document independent student research.
The same GPT-6.1-sol reviewer also checked the adaptive, fixed early-stop
and offline totals from clarifications.json via inline Python. The reviewer
compared all 3,628,800 fixed orders per mode. Conditional skipping was
tested separately with exhaustive three-bit cases.
