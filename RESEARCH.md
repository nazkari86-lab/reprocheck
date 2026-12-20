# ReproCheck

Start with the [0.61.0 sensitivity analysis](benchmarks/pairing_stress/) and [current research report](docs/infomatrix/Paper/ReproCheck-EN.pdf). The studies below retain their original version numbers and evaluation scopes.

[![CI](https://github.com/nazkari86-lab/reprocheck/actions/workflows/ci.yml/badge.svg)](https://github.com/nazkari86-lab/reprocheck/actions/workflows/ci.yml)
[![Python 3.11-3.14](https://img.shields.io/badge/python-3.11--3.14-3776ab.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f855a.svg)](LICENSE)

ReproCheck follows a result from the claim in a report to the rows behind it.
It checks the individual scores, examines the split and the notebook, and can
certify a paired comparison without releasing the entire prediction table.
Uploaded code is inspected statically.

## Can the scoring rule change the top five?

**ReproCheck 0.59.0** certifies the ordered top five, including ties,
for every real weight from 1 to 3 assigned to decisive wins and losses.
The ranking can change within that range. On the GPT-4.1 hard-prompt
panel, GPT-4.1 and Gemini 2.5 Flash switch fourth and fifth place at
approximately **1.02181**. A certificate identifies the exact point and
shows which judgments were needed to find it.

[Download the offline demo in Russian](https://raw.githubusercontent.com/nazkari86-lab/reprocheck/main/docs/weight/WEIGHT.html)
 · [Русское руководство](benchmarks/weight/README-RU.md)
 · [Method and evidence](benchmarks/weight/README.md)
 · [Research materials](docs/weight/)

Save the HTML file and open it in a browser. To check a published example
using Python 3.11+ without installing ReproCheck, run these commands from the repository.

```sh
cd benchmarks/weight
python3 -I -B -S verify.py panel.json report.json --reverse reverse.json
python3 -B -S check.py
python3 -B -S repair.py
```

On two Arena-Hard v2.0 hard-prompt panels, a replay opened **11,475 of
26,973** reverse judgments. Including the first pass, this saves **28.73%**
against evaluating both orders everywhere, or **5.33%** against a neutral
query order with the same stopping rule. All four new panels and five
previous panels match full enumeration of the score intervals. In three
of the four new panels, combining the logs for the two endpoint weights
still left plausible alternative orders inside the interval.

These are fixed public judgments under a pooled score defined in this
repository. The experiment measures how much evidence determines a ranking.
It does not measure human preference, dollars saved or live model performance.
AI assisted with research, code, analysis and documentation.

## Must a judge read every pair in both orders?

ReproCheck 0.58.0 recovers the ordered top five, including ties, against
a fixed reference. Start with the first pass. The next requested cell
depends only on the first pass and the reverse judgments already supplied.
You can replay an archive, save the sparse log and verify it without the
complete reverse table.

```sh
B=benchmarks/swap
reprocheck order-swap --panel "$B/panel.json" --reverse "$B/reverse.json" --save seen.json > result.json
reprocheck order-swap --panel "$B/panel.json" --session seen.json --check result.json
python3 -I -B -S "$B/verify.py" "$B/panel.json" seen.json
```

Across five Arena-Hard v0.1 judge panels this rule opened 28,336 of
66,000 reverse judgments. Including the first pass, that is 94,336
instead of 132,000 judgments. A much simpler loss-first order took
28,339 reverse judgments. The useful reduction largely comes from early
certification. The archive contains missing verdicts. For GPT-4 Turbo
the same five candidates qualify under all replacements for nine missing
votes, but their internal order can change. This target uses fixed
weighted scores. See [the experiment, controls and limitations](benchmarks/swap/README.md).

## Can the ranking survive one wrong response?

Version 0.57.0 extends the same review session to a single incorrect reply
anywhere in the transcript, including a repeat. The protected policy chooses
which answers to confirm. On a conflict it asks a third time and resolves
any remaining uncertainty. With numbered ballots instead of a fixed ruling,
it tolerates arbitrary disagreement among voters and one transcription
error. Ballots must remain available to be read again by ID.

```sh
reprocheck order-session --one-error --panel examples/errata.json --decide q1 keep --save once.json
reprocheck order-session --one-error --panel examples/errata.json --session once.json --decide q1 apply --save twice.json
reprocheck order-session --one-error --panel examples/errata.json --session twice.json --decide q1 keep
reprocheck order-session --ballots 100 --panel examples/errata.json --decide q1:1 support
```

For the 50 proposed interventions below the exact minimum expected cost
on clean paths with one-error protection is 17.90454 under the fair design.
The strong comparator needs 17.93579. The 5% saving target failed. A
second experiment separates disagreement among people from mistakes in
reading recorded votes. See [the checks and limitations](benchmarks/one_error/README.md).
Two matching wrong replies can defeat the guarantee.

## When can the reviewer stop?

Version 0.56.0 turns the fixed set below into a resumable sequence of
questions. The reviewer can choose the next question based on earlier
answers, use the best fixed priority with free skips, or minimize worst-case
depth. All policies preserve win, tie and loss for every possible completion.

```sh
reprocheck order-session --panel examples/errata.json
reprocheck order-session --panel examples/errata.json --decide q1 apply --save first.json
reprocheck order-session --panel examples/errata.json --session first.json --decide q2 keep --save done.json > ranking.json
reprocheck order-session --panel examples/errata.json --session done.json --check ranking.json
```

Under independent 50% decisions the best adaptive and skipping orders both
need 10.0498 questions in expectation on the 21-question panel. The 5%
improvement target failed. At worst 21 are still necessary. On 176 small
test panels derived from published votes, the locked policies cost 424 and
427 queries. Only one win survived all optimal tie choices.
See the [technical record and offline checker](benchmarks/adaptive_review/README.md).
The simulation concerns ordering, not the factual correctness of the keys.

## Which disputed questions must a reviewer settle?

Version 0.55.0 finds the smallest fixed list of decisions that determines
every win, loss and tie in every subject, language and pooled view. Keep the
key or apply one proposed replacement or withdrawal per source. For every
necessary question it exhibits two scenarios differing only on that question.
It also counts the exact number of contexts in which the decision matters.

```sh
reprocheck order-errata --panel examples/errata.json > audit.json
reprocheck order-errata --panel examples/errata.json --check audit.json
```

In this example neither q1 nor q2 changes a comparison by itself. Together
they turn a lead into a tie. Both need review. q4 can affect scores without
changing the order. This certificate concerns rankings under the listed
actions. It cannot determine factual correctness. The [external audit
replay](benchmarks/errata/README.md) includes the complete input format,
evidence and limitations. Keep the report private if the data are private.

## Can a multilingual ranking survive corrections to the same question?

Version 0.54.0 adds a public sensitivity audit. A source key change applies
one replacement letter across all translations of a question. Individual
overrides can then change any cells, including cells on corrected questions.
An invalid response remains wrong. The audit finds the fewest shared changes
needed for any rival to catch the winner under the local allowance. It
returns concrete edits and the minimum local budget one step earlier.

```sh
reprocheck order-translations --panel examples/translations.json --common 1 --local 1 > audit.json
reprocheck order-translations --panel examples/translations.json --common 1 --local 1 --check audit.json
```

An optional fourth item field lists the available answer letters in increasing
order, such as `"ABCDF"`. A prediction outside that list stays wrong. Omission
retains the original A–J stress test. The example survives one shared and
one local change. Two shared changes
can destroy its lead. The checker recomputes the public report. Use this
only with public data or in a private analysis environment since the report
reveals scores and edits. The [translation experiment](benchmarks/translations/README.md)
includes replay instructions for six languages and four subjects.

## Can a judge safely name the winner?

Version 0.53.0 adds a judge for up to 32 multiclass models on 20,000
aligned rows. Freeze the public predictions and a partition into groups.
Each message either names a unique hit-count winner that survives
arbitrary corrections to any one group, or abstains. On adjacent label
tables the probability of each event can increase by a factor of 5/4 for
one row or 2 for a whole group, plus 0.000001 in either case. Both
constraints hold for one release including abstention. This makes no
independence assumption on labels. It is a different privacy criterion
from the conditional odds experiment below.

```sh
reprocheck order-winner --panel examples/winner.json
reprocheck order-winner --panel examples/winner.json --audit examples/winner-key.json
reprocheck order-winner --panel examples/winner.json --release examples/winner-key.json > receipt.json
reprocheck order-winner --panel examples/winner.json --check receipt.json
```

The 15-row toy has probability 61/16000000. Expect silence in a single
draw. Keep the audit and the key private. Bind the panel with --sha256,
set --corrections before touching the key and never reroll. Checking a
receipt establishes reachability only. See the [joint bound, assumptions
and public multiclass replay](benchmarks/winner/README.md).

## One decision for a complete test

Version 0.52.0 can compare two binary classifiers on the complete public
table of up to 20,000 predictions. One bit can confirm an absolute lead of
at least two hits. A refusal is inconclusive. The public table, policy
and comparison must be fixed before labels are opened.

```sh
reprocheck order-gap --panel examples/whole.json --whole-test main
reprocheck order-gap --panel examples/whole.json --whole-test main --release examples/whole-key.json > receipt.json
reprocheck order-gap --panel examples/whole.json --whole-test main --check receipt.json
```

The main rule requires at least 18 disagreements. After conditioning on a
target answer and up to one known answer, assume the number of first-model
wins on disagreements is a mixture of fixed offsets plus 16 independent
Bernoulli variables with probabilities in [1/6,5/6]. Up to 1% of each
conditional distribution may be arbitrary. The mixture can change with
the target. This assumption requires external justification. Counting
disagreements alone cannot verify it.

The single-message odds multiplier lies in [4/5,5/4] under that model.
Do not reveal the draw, reroll or publish alternative policies together.
Receipt checking tests reachability only. See the [exact bounds, public
replay and paired experiment](benchmarks/whole_test/README.md).

## Can a judge certify more results without losing any earlier confirmations?

Version 0.51.0 computes the best expected confirmation rate under uniform
binary keys, with an exact upper bound even for rules using private coins.
The preserving policy keeps every confirmation from the deterministic
rule at the selected prior width. The unrestricted policy can trade them
away. An optimum under fair keys can lose coverage on real predictions.

```sh
reprocheck order-gap --panel examples/gap.json --private-coin preserve
reprocheck order-gap --panel examples/gap.json --private-coin unrestricted --prior-denominator 6
```

These commands plan without labels. For one experimental release add
`--release examples/gap-key.json`. Keep the draw private. Never reroll,
publish both results, or give the reader a seed. The odds calculation covers
the bit under the stated independent prior model. No authentication of
the sampling is provided. The pinned verifier below still checks only its
original deterministic policy. See the [exact bounds, separated TabRepo
inputs and failed transfer target](benchmarks/private_coin/README.md).

## Did the judge apply the rule, even when declining to certify?

Version 0.50.0 adds a pinned check for the default single-bit policy below.
For each test the judge commits to the binary answers on the rows where
the two models disagree. A public proof covers either answer, including
abstention. A separately pinned list of tests makes omissions detectable.
The Rust tool and the offline WebAssembly reader share the verifier.
The Python command below remains a planner and a reachability check.

See the [technical replay and CLI](benchmarks/pinned_gap/README.md).
This experiment uses previously published OpenML runs. The judge can still
enroll incorrect answers. Obtain the expected digest independently. The
one-bit odds calculation concerns the message alone. Hiding additional
information in the proof relies on cryptographic assumptions and honest
randomness. This research prototype has no independent security audit.

## What if the reader already knows a test answer?

Version 0.49.0 can publish a single bit confirming an absolute difference
in correct prediction counts. The default threshold is two hits. The
reader may know one other answer. Their prior for every binary label
can be anywhere from 1/3 to 2/3, independently. Both publication and
abstention must multiply the odds on any unknown answer by a factor
between 4/5 and 5/4. This is a model assumption, not an empirical estimate.

```sh
reprocheck order-gap --panel examples/gap.json
reprocheck order-gap --panel examples/gap.json --release examples/gap-key.json > result.json
reprocheck order-gap --panel examples/gap.json --check result.json
```

Choose the threshold, panel, prior bound and rule before seeing the
labels. Publish at most one receipt. True certifies the stated gap
under honest execution. False means no claim. Both outcomes convey
information. This Python command checks reachability only. The claim has
no direction and gives no test of significance. Other disclosures,
correlated beliefs and other sources of information are out of scope.
The [OpenML audit](benchmarks/conditional_gap/README.md) checks the
decision rule and both possible messages on 20 paired classification
tasks. Use two binary columns, at most 20,000 rows and 32 disagreements.

## How many extra answers could this leaderboard help someone guess?

Version 0.48.0 limits the increase in correct binary guesses on one panel.
Each possible answer key is covered. Before and after seeing the published
prefix, the observer guesses the more probable label on each row. The vote
model starts with one pseudo-vote per class. Ties may break either way
on each row, with the same choice when tied both times.

```sh
reprocheck order-stop --panel examples/stop.json --max-gain 1
reprocheck order-stop --panel examples/stop.json --max-gain 1 --also-uniform
reprocheck order-stop --panel examples/stop.json --max-gain 1 --ties-only
```

The first rule bounds this vote observer. The second imposes the same
limit on an observer starting with independent fair coins as well. The
third checks both observers and reports only whether selected pairs have
the same number of hits. Its pair list is selected without answers. Choose
one rule before consulting the private key. Use that same command with
`--release examples/stop-key.json` once. Repeating disclosures can invalidate
the limit. A limit applies to the increase in hits, not the number already
guessed correctly or a change in confidence. Other guesses, information
and priors are outside the guarantee. Panels support 2–4 models and
1–32 rows. See the [algorithm and independent audit](benchmarks/hit_ceiling/README.md).

## Does the length of a leaderboard give away a test label?

Version 0.47.0 audits the decision to stop revealing a ranking. In the
eight-row example the same two positions can leave 13 possible keys or
only four, depending on the rule for shortening the list. Under the local
rule the four remaining keys agree on four answers.

```sh
reprocheck order-stop --panel examples/stop.json --pool
reprocheck order-stop --panel examples/stop.json --pool --release examples/stop-key.json > public.json
reprocheck order-stop --panel examples/stop.json --pool --check public.json
```

Rows are binary prediction strings in model order. The test key is separate.
The planning report shows the possible outputs. Release emits only a public
prefix. Check verifies that the rule permits that output. It does not
authenticate the key or the reported performance. Use one precommitted
policy per panel. Never expose private labels in the public panel.

The default checks every next prefix before continuing. Optional `--pool`
can hide several entire sibling branches together, optimizing expected
pair coverage within a one-step lookahead policy class. Both enforce
individual ambiguity under one release. Optional `--half` also retains
at least half of each label's prior probability under two working priors.
The [38-task audit](benchmarks/adaptive_prefix/README.md) separates
the first comparison, its missed coverage target and the later optimization.
These rules assume no other information about the hidden labels.

## Decide what to publish before seeing the leaderboard

Version 0.46.0 computes the expected number of additional correct guesses
and the maximum number of individually determined answers over all attainable
rankings. The planner uses only model responses, old labels, the list of
changed items and two vectors of unchanged scores. It rejects input containing
the actual ranking or the revised answer key.

```sh
reprocheck order-plan --tables examples/release.json --max-extra-milli 1000 --max-forced 0
```

Depth zero withholds a ranking. The default allows one additional expected
hit under each of two illustrative priors and requires every individual
answer to remain ambiguous in every outcome. These limits are configurable.
The [planning experiment](benchmarks/release_planning/README.md) compares
the forecasts with actual gains on four public splits, including ties and
negative results. An expected budget does not cap the realized gain.

## What changes when two rankings are published together?

Version 0.45.0 counts the possible answer keys behind two rankings of the same
edited questions. In this two-question example one list of winners permits two
keys and the other permits three. Each question can take either alternative
under each separate release. Only one key survives both lists.

```sh
reprocheck order-overlap --views examples/two-orders.json
```

The [two-table experiment](benchmarks/double_release/README.md) uses archived
BERT and RoBERTa responses with ChaosNLI votes. The individual answers remain
ambiguous on all four real splits. The optional Rust verifier checks that
both rankings use the same commitments. The counting command reads public
tables and orders only. It does not authenticate them.

## What can someone deduce from the ranking alone?

Version 0.44.0 adds a check for arbitrary partial answer assignments. If
the lower bound is d, any allowed choices for any d edits can be completed
to the same ordered prefix. Other answers may change. A reported upper
bound below the panel size comes with an incompatible partial assignment.
For this toy tie any one of the two edits can take either label. Giving
both questions the same label breaks the tie. The first center proves
only a lower bound of zero. Inspect the gap before interpreting a result.

```sh
reprocheck order-radius --panel examples/key-panel.json --witness examples/key-center.json --top 1
```

The optional [Rust and WebAssembly experiment](benchmarks/sealed_rank/README.md)
checks an actual prefix against a previously pinned set of hidden labels.
It uses aggregated range proofs. The Python command studies the public
order and a hypothetical completion, independently of that protocol.

## Can an evaluator check the ranking without identifying every answer?

Version 0.43.0 handles known responses and a list of changed single-answer
keys. Models giving the same response on an item always receive the same
grade. The checker handles both independent alternatives and linked choices.
Try this minimal tie with three classes and two corrected items.

```sh
reprocheck order-keys --panel examples/key-panel.json --options examples/key-joint.json --top 1
reprocheck order-keys --panel examples/key-panel.json --options examples/key-independent.json --top 1
```

The first example permits two keys, both giving a tie. The independent
lists permit four keys, including two strict winners. An undetermined result
gives two explicit lists of zero-based option indices. The top cutoff includes
all ties. To pin both files and the cutoff pass an independently received
digest using --sha256.

The panel gives the class count, ordered model names, fixed hits on all
unchanged items and rows [ID, old class, model predictions]. Classes start
at zero. A prediction of -1 always misses. Each edited ID belongs to exactly
one block. Inside a block one complete option is used. The reader trusts the
input and membership of the actual key in the permitted set. The number of
fixed labels measures logical certainty within that set. It gives no privacy
guarantee. See [the six-panel experiment](benchmarks/key_sets/README.md).

## What evidence survives a change to the answer key?

Version 0.42.0 handles known removals and changes to a **different single
correct answer**. Reuse the old binary score table. Each old hit on a
changed item now scores zero. The holder can prove an ordered top k with
a minimum number of individual updated grades on the old misses. A
reader can check the proof without the remaining grades.

```sh
reprocheck order-repair --scores examples/batches.csv --changes examples/edits.csv --top 2
reprocheck order-repair --scores examples/batches.csv --changes examples/edits.csv --top 2 --updates examples/new-grades.csv --publish proof.csv
reprocheck order-repair --scores examples/batches.csv --changes examples/edits.csv --top 2 --updates proof.csv --sha256 PIN
```

Use the issuer's published.sha256 as PIN via a trusted channel. It binds
all three files and the cutoff. Changes use item_id,action with drop or
replace. Omitted items stay unchanged. Updates use item_id,model,hit with
0 or 1. For publication supply every old miss on replaced items. For
verification a subset suffices. Hidden grades vary independently. With
insufficient evidence the command gives two possible orders. Check the
status field because an undetermined result is a successful calculation.
The public lower bound can be weaker than the full-data optimum. Counts
measure disclosure given trusted inputs, excluding the work of rescoring.
See [the corrected-key study](benchmarks/rekey/README.md).

## Which question should a reviewer check next?

Version 0.41.0 can ask for one decision at a time. The reviewer initially
knows the original binary score matrix. No totals or batch counts are needed.
The policy is global deletion of a row for every model. Any subset of the
unreviewed rows can still be removed. Model order uses retained hits,
including all ties through the cutoff.

```sh
reprocheck order-review --scores examples/batches.csv --top 2
reprocheck order-review --scores examples/batches.csv --top 2 --reviewed examples/partial-flags.csv
```

Only enter decisions actually made, one row per item_id with exclude 0 or
1. Optionally pin the score file using --sha256 with the initial digest.
A pending response provides two possible rankings and a next item. A
certified response fixes the whole requested prefix, including ties. The
guarantee is conditional on trusted scores and supplied decisions. The
batch column is ignored here. See [the transfer experiment](benchmarks/live_rank/README.md).

## How much evidence does a ranked list need?

Version 0.40.0 checks an ordered prefix including ties. Given binary scores
and trusted exclusion counts by batch, a holder can reveal a shared subset
of the flags and prove that every compatible completion yields the same
prefix. An optional supplement lets a reader check a stronger lower bound
on the necessary disclosure. Each opened batch costs its entire row count.

```sh
reprocheck order-share --scores examples/batches.csv --labels examples/batch-flags.csv --top 2 --policy remove --folder order
reprocheck order-verify --scores examples/batches.csv --folder order --sha256 PIN
```

Supply the returned anchor digest as PIN through an independently trusted
channel. See the [shared ranking audit](benchmarks/shared_order/README.md)
for the public assumptions, limits and 42-model transfer experiment.

## Which comparisons survive missing row IDs?

Version 0.39.0 certifies the smallest and largest hit difference when only
the original class of a revised reference is known. Both predictors must
use the same row matching. On the 102-column ModelSelector ImageNet panel
with Google ReaL labels, 1,622 of 5,151 pairs retain a strict order under
every within-class permutation. Subtracting separate score ranges certifies
774. These are deterministic order guarantees conditional on the data,
without a probability or significance interpretation.

```sh
reprocheck link-bounds --rows examples/linkage.csv --proof links.json
reprocheck link-verify --rows examples/linkage.csv --proof links.json
```

The second command checks both attaining permutations and integer lower
bounds without optimization. The [linkage audit](benchmarks/linkage/README.md)
explains the input schema, exact guarantees and their limits.

## Can two releases contain the same predictions?

Version 0.38.0 checks provenance before score sensitivity. It can recover a
candidate correspondence without row IDs, column names or label dictionaries.
An independent verifier checks every cell against both input files. A match
means equal partitions up to permutations and per-model code changes. It does
not identify the underlying images or establish the meaning of a label.

```sh
reprocheck table-match --left examples/match-left.csv --right examples/match-right.csv --proof witness.json
reprocheck table-verify --left examples/match-left.csv --right examples/match-right.csv --proof witness.json
```

Use a new proof path. Inspect the JSON status. A successful search command
can report `distinct` or `unresolved` and leave no proof. See the
[external release audit](benchmarks/codebook/README.md) for the protocol,
controls, interpretation and input limits.

## Are the model and reference using the same class codes?

Version 0.37.0 checks the code dictionaries before asking which comparisons
to review. On an external ImageNet panel, one of 102 predictors spans 0–999
while the reference spans 1–1000. Its published score of 556/50,000 is
reproducible. The one-step offset suggested by the observed ranges yields
37,387/50,000. This is a sensitivity analysis. Only the original producer
can confirm the intended mapping. See the [study](benchmarks/reassessment).

```sh
reprocheck class-audit --rows examples/class-codes.csv --classes 3
reprocheck review-rescore --rows examples/reassessment.csv
```

The first command reports candidate offsets separately, preserving the
input. It requires complete contiguous numeric vocabularies to suggest a
change. The second accepts categorical predictions and a JSON array of
accepted class strings in each reviewed CSV row. Blank means unknown.
An empty array excludes that item. Equal predictions never contribute a
discordance. If the current review suffices, the result includes a smallest
subset proving the individual two-sided McNemar decision at .05.

## Can the reader check that a proof is the shortest possible?

Version 0.36.0 adds a verifier for a whole family of individual comparisons.
Give a reviewer the trusted binary scores, selected exclusion flags and an
independently pinned digest. The reviewer recomputes which comparisons were
selected, checks that every completion gives the same decisions and bounds
the number of labels **any** compatible proof must disclose.

```sh
reprocheck review-share --scores examples/public-scores.csv --top 1 \
  --labels examples/public-flags.csv --hide examples/public-hide.txt \
  --policy "test exclusion rule" --folder proof
reprocheck review-verify --scores examples/public-scores.csv --folder proof \
  --sha256 <replace-with-the-trusted-anchor-digest>
```

In this nine-row example eight openings force the decision. Seven might
suffice under a different value of the one hidden label. The verifier
reports the interval and leaves `verified_minimum` empty. Omitting `--hide`
asks for a greedy disclosure. Optional `--weights` can strengthen the
bound. The [public proof study](benchmarks/public_proof) tests this limit
on 158 simultaneous comparisons from each of four CIFAR-10H settings.
The hash detects changes after pinning. The issuer remains responsible
for the original scores and labels.

## Which comparison should a reviewer check first?

Version 0.35.0 ranks pairs by the smallest number of arbitrary exclusions
that could change their original individual McNemar decision. For a chosen
pair, ask for the next item or extract a smallest proof from the labels
already reviewed. These commands use one binary score per system and item.

```sh
reprocheck review-triage --scores examples/review.csv
reprocheck review-minimum --scores examples/review.csv --pair A B
reprocheck review-minimum --scores examples/review.csv --pair A B --labels examples/decisions.csv
```

Use CSV fields item_id,exclude for labels. Set 1 to exclude an item for
both systems and 0 to retain it. Unchecked rows can be blank or absent.
The final decision must hold under every way of resolving the remaining
items. For a single test this supplies a deterministic alternative to
the family-level sampling workflow below.

Our [CIFAR-10H study](benchmarks/certificate_cost/README.md) checks two
panels of 80 models. In the primary panel, the first 158 comparisons out
of 3,160 included all 21 decisions that changed after applying a fixed
exclusion rule. Only 21 of the 158 changed. The evaluation measures
review cost and does not establish the accuracy of human labels.

## How much can a reviewer conclude from one random sample?

Version 0.34.0 freezes a score table, exclusion policy, method and review sample.
After review it bounds how many flagged questions might remain and reports which
paired decisions must agree with a complete review within a 5% audit risk.
This applies jointly to all pairs, including a recomputed Holm correction.
It assumes fixed labels and one honest draw of predetermined size.

```bash
reprocheck review-draw --scores examples/review.csv --policy "Exclude invalid keys" \
  --budget 8 --folder outputs/draw
# Save the printed digest separately before filling every exclude field with 0 or 1.
reprocheck review-check --scores examples/review.csv --folder outputs/draw --sha256 "$DIGEST"
```

The [sampling experiment, proof and offline replay](benchmarks/review_risk/README.md)
include an adverse primary result. At 5% review, splitting the risk budget
across directions certified fewer Holm decisions on average than a single
global bound. Results depend on review size and the exclusion rule.

## What if the answer key is disputed?

The [MMLU audit](benchmarks/key_audit/README.md) matches 79 Stanford HELM
systems with 5,653 questions annotated by MMLU-Redux. It compares review
orders and shows how many paired decisions are stable under any further
exclusions up to a given limit. At a 5% review budget the combined heuristic
beat consensus on its two planned endpoints but had higher gap error than
no review and 30 of 32 random orders. All controls are retained.

Version 0.33.0 checks a paired comparison when each question can have more
than one plausible answer key. Both models must use the same key on each
question. Different questions may be resolved independently. The command
gives sharp limits on the success-count difference and exact two-sided
McNemar p, including attainable counts of discordant answers.

```bash
reprocheck key-bounds --rows examples/disputed-keys.csv
```

The CSV header is `item_id,pred_a,pred_b,key,allowed_keys`. Use A–D, or
`-` for a prediction that cannot receive credit. The original key is a
single letter. List the possible keys as distinct letters, e.g. `BD`.
An omitted original key must change. The example is synthetic.

## Does the same answer receive the same grade?

Version 0.32.0 audits published grades before testing a difference in accuracy.
For each item it checks whether the same parsed answer ever receives both
binary grades. It counts the fewest grade edits needed for consistency and
bounds the result of a paired test over **all** consistent assignments to
disputed groups. It can also show the effect of accepting strictly equivalent
unsigned integer spellings with and without thousands separators.

```bash
reprocheck grade-audit --rows grades.csv --pair A B
```

Use CSV columns `item_id,model_id,answer,score,reference`. The last field
is optional. The aliases `cleaned_response` and `label` are accepted.
Use already processed answers and one row per system and item. Empty answers
retain their scores but are excluded from grouping. The selected systems must
cover all items. Use the same dataset split and a common grading policy.
If graders consider intermediate reasoning, a matching final answer need not
imply an identical score. The report can contain text from the input.

The [three-source GSM8K evaluation](benchmarks/grading_invariance/README.md)
separates natural observations from controlled edits and includes a negative
control. Label consistency, equivalence of numbers and correctness under a
published rubric are three different questions.

The [review planner](benchmarks/grading_invariance/README.md#which-question-should-the-reviewer-ask-first)
asks which grade to check next when the correct grades are unknown. It
supports one comparison or the whole family. The offline demo also lets
the reviewer test whether a single common rule resolves all ten groups.

## Can a reviewer check a comparison from five rows?

In a published BoolQ score matrix, two models got 894 and 863 of the same
1,000 items right. With those totals alone, the exact two-sided McNemar test
can fall on either side of 0.05. Four shared failures still allow p up to
0.050118. Five lower the upper limit to 0.049139. Five is the minimum
number of individual paired outcomes needed here, assuming trusted totals.
The publisher uses all rows. The reviewer verifies a short proof against a
separately trusted commitment. The authors of the dataset supplied scores.
This comparison is our illustration.

From an installed 0.41.0 build, run `reprocheck serve` and open
[the interactive BoolQ example](http://127.0.0.1:8000/compare/demo).
The repository also includes the [source and attribution](src/reprocheck/demo_data/paired-boolq-LICENSE.md).

```bash
reprocheck compare-bounds --items 1000 --correct-a 894 --correct-b 863
reprocheck compare --scores src/reprocheck/demo_data/paired-boolq.csv \
  --context "BoolQ, Llama 3.3 70B Instruct vs o1-mini" --output-dir outputs/boolq
reprocheck verify-comparison --anchor outputs/boolq/anchor.json --witness outputs/boolq/witness.json
```

The [method, proof, limitations and replay](benchmarks/paired_disclosure/README.md)
cover 4,653 complete comparisons and an exploratory sensitivity analysis of
7,204 incomplete pairs. The two source collections yield separate estimates.
The test concerns paired accuracy on a shared fixed split. The result does
not estimate the prevalence of errors in arbitrary publications.

Evidence Trial v19 is a preregistered, three-arm external validation workflow.
Current status: protocol/scaffold only; no scored external result. The trial is
designed to test whether raw-artifact recomputation improves contradiction recall
at a maximum 5% false-accusation rate; it does not yet establish that claim.

ReproCheck-ML is the 2026–2027 research extension. It adds multilingual claim discovery,
structured extraction, complete evidence ranking, and calibrated `verify / review /
abstain` routing while reserving every final verdict for the deterministic verifier.
Current status: implementation and preregistration scaffold are complete; the authentic
owner-disjoint corpus, hidden test, and prospective cohort are not complete, so there is
no external ML performance claim yet.

## What ReproCheck verifies

- Extracts classification, segmentation, and detection metric claims from
  Russian or English Markdown, TXT, text-extractable DOCX/PDF, saved textual
  Jupyter outputs/markdown, and JSON reports, including structured metric names
  and Markdown/HTML result tables. Scanned images require external OCR.
- Preserves scoped table metrics such as `box_ap`, `mask_ap`, `keypoint_ap`,
  `proposal_ar`, and `pq`, while rejecting ambiguous multi-number cells.
- Recomputes classification metrics from a `predictions.csv` file. Ordinary
  accuracy, balanced accuracy (mean recall across classes present in the true
  labels), and chance-adjusted balanced accuracy are checked separately.
  The adjusted metric requires at least two true classes. Explicitly named F1,
  precision and recall averages are checked against their own calculations.
  Binary averages require two classes and an explicit positive label. See the
  [worked example with 175 published ArrowHead predictions](examples/balanced-accuracy).
- Recomputes regression MAE, RMSE, and R² from numeric predictions, including
  valid negative R² values.
- Recomputes binary AUROC, AUPRC, log-loss, and Brier score from an optional
  `y_score` probability column with an explicit positive label.
- Recomputes binary hard Dice and hard IoU from pixel/label predictions.
- Independently recomputes detection `mAP50`, `mAP75`, and `mAP50-95` from
  ground-truth and predicted bounding boxes.
- Supports binary, macro, and weighted multiclass averaging with an explicit
  positive label.
- Accepts precomputed evidence from `metrics.json`, long-form CSV, or a
  selected experiment row in a wide CSV table.
- Detects exact, normalized, group, and deterministic lexical near-overlap
  between train and test CSV files. Hybrid mode targets typos and word-boundary
  changes; ordered-token mode additionally penalizes meaning-changing reorderings.
- Statically flags suspicious notebook execution order, preprocessing before a
  split, fitting on test-derived aliases through a bounded AST data-flow graph,
  and missing common seed declarations.
- Records artifact hashes, metric methods, confidence intervals, parameters,
  and an integrity checksum in a machine-readable report.
- Distinguishes a metric copied from supplied evidence (`supported`) from one
  independently recomputed from raw predictions (`verified`).
- Emits a hashed evidence graph linking artifacts and experiment context to
  metrics, report claims, and audit findings.
- Extracts canonical minimal witnesses for report/metric mismatch,
  metric-source conflict, and exact train/test overlap. Verification repeats
  typed grounding and cardinality search; exact-overlap verification also
  reopens the hash-bound CSV files and recomputes overlapping identities.
- Runs a four-level information ablation that separates report-only, supplied
  evidence, artifact-aware, and graph-certified capabilities.
- Generates a label-hidden two-reviewer packet and scores frozen independent
  annotations without silently treating missing external review as complete.
- Rejects conflicting evidence instead of silently choosing one source.
- Generates a standalone HTML report and provides a local web interface.

## Quick start

To use the comparison features, install the local source checkout with
`python3 -m pip install -e .` or use the 0.46.0 wheel in the research package.
The earlier published 0.28.0 release below supports the original audit demo.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install \
  https://github.com/nazkari86-lab/reprocheck/releases/download/v0.28.0/reprocheck-0.28.0-py3-none-any.whl
reprocheck demo
```

For development and complete scientific reproduction, use a source checkout:

```bash
git clone https://github.com/nazkari86-lab/reprocheck.git
cd reprocheck
python3 -m venv .venv
source .venv/bin/activate
make install
reprocheck demo
reprocheck graph --certificate outputs/demo-audit.json --output outputs/demo-graph.mmd
reprocheck witness --certificate outputs/demo-audit.json --finding-index 0 --artifact-dir examples
reprocheck verify-witness --certificate outputs/demo-audit.json --witness outputs/witness.json --artifact-dir examples
reprocheck witness-benchmark
reprocheck witness-source-benchmark --protocol benchmarks/witness_source/protocol.json
reprocheck check examples/reprocheck.json --output-dir outputs/project --html
reprocheck benchmark
reprocheck ablation
make expanded-experiments
make upstream-corrections
make upstream-discovery-v2
make upstream-discovery-v4
make upstream-discovery-v5
reprocheck study --corpus benchmarks/real_artifacts
reprocheck review-prepare --corpus benchmarks/holdout_v07_artifacts
reprocheck serve
make rknp-demo
make gate
```

Optional multilingual training uses a pinned compact encoder and remains separate from
the default installation:

```bash
python3 -m pip install -e '.[ml]'
reprocheck ml-corpus-validate --corpus corpus.json --annotations annotations.json --sources-root sources
reprocheck ml-split --corpus corpus.json --annotations annotations.json --sources-root sources --output split.json
reprocheck ml-train --model sparse --rows train-rows.json --corpus-sha256 CORPUS_SHA --split-sha256 SPLIT_SHA --output sparse-model.json
reprocheck ml-calibrate --records validation-records.json --corpus-sha256 CORPUS_SHA --split-sha256 SPLIT_SHA --model-sha256 MODEL_SHA --output calibration.json
reprocheck ml-evaluate --records hidden-test-records.json --calibration calibration.json --phase test --output result.json
```

The transformer alternative is selected with `--model transformer`. Saved model files,
the exact base-model revision, environment, corpus, split, and training rows are all
hash-bound. Test labels cannot be used by training or calibration APIs.

The primary natural-error evidence is `make upstream-corrections`: 17
independent merged upstream corrections containing 56 selected corrected claims
from 12 repositories and nine organizations. Every before/after file is frozen
at an immutable commit and all 56 claims are visible to ReproCheck's parser. Six
cases are additionally checked against immutable raw evidence. The first 12
cases are retrospective; five more are the complete accepted subset of a frozen
25-result GitHub search cohort, with a recorded reason for every exclusion. This
is not a random sample or an estimate of recall over every repository defect.
The target replays the committed source snapshot with hash verification, so it
works even when a historical upstream URL is no longer available.

The stricter prospective study, `make upstream-discovery-v2`, froze its protocol
and evaluator before retrieval, selected 75 pull requests deterministically
from three query-conditioned frames, and labeled eligibility without using
ReproCheck output. Three natural corrections with 15 selected claims were
eligible. Frozen 0.18.0 recovered 0/3 cases and 0/15 claims; the explicitly
post-inspection development parser recovers 3/3 and 15/15. The failures remain
committed. Because only three eligible cases were found (4.0% yield; Wilson 95%
CI 1.37%-11.11%), this is evidence of a corrected failure mode, not a universal
recall estimate.

The larger source-unseen v4 study froze a 0.20.0 wheel and ten query frames
before retrieval, deterministically sampled 250 previously unseen merged pull
requests, and blind-labeled every candidate. Six like-for-like corrections from
six independent repository owners were eligible. Frozen 0.20.0 recovered 0/6
complete cases and 3/96 initially selected claims. Three malformed labels were
then transparently adjudicated because their frozen snippet contained no target
value; the immutable original labels and zero-shot result remain preserved.
Post-inspection 0.21.0 recovers 6/6 cases and 93/93 valid claims. For three
cases, corrected reports were independently reproduced from 1,986 question
rows, 390 runs per arm, and 35,555 prediction rows. This remains a
query-conditioned six-case cohort, not a population-wide recall estimate.

The broader v5 study sampled 432 merged pull requests from 432 previously unseen
repository owners across 24 frozen search frames and blind-labeled every candidate.
Eleven natural corrections with 34 selected claims were eligible. Frozen 0.21.0
recovered 0/11 cases and 0/34 claims; this failure is immutable. The post-inspection
development parser recovers 11/11 and 34/34 by adding general support for decorated
prose, row-labeled and compound tables, scaled quantities, LaTeX-like prose, and TSV.
That perfect development score is not fresh external validation and is not reported as
such; see [`benchmarks/upstream_discovery_v5`](benchmarks/upstream_discovery_v5).

The fresh v7 holdout froze 0.22.0 before sampling 160 additional independent owners.
Four cases with 11 claims were eligible. Zero-shot recovery was 1/4 complete cases
(Wilson 95% 4.6%–69.9%) and 5/11 claims (21.3%–72.0%). The immutable failures remain
the external score. Post-inspection 0.23.0 recovers 3/4 and 9/11; the remaining
hashfile-size case uses a distinct artifact-size metric instead of being mislabeled as
memory. The accidentally unblinded v6 attempt is explicitly invalidated and unscored.

Three later cross-project studies deliberately increased format diversity and
claim density. Their immutable zero-shot results remain negative: v10 recovered
2/20 complete documents and 32/155 claims; v11 recovered 1/25 and 38/237; v12
recovered 1/20 and 26/190, with 26/41 block-level predictions correct. After
inspecting v12, 0.27.0 exactly matches all 190 selected outcomes in all 20 blocks
without extra predictions. That 20/20 replay is regression coverage, not fresh
generalization evidence. A separately preregistered unseen holdout is required
before claiming that the external-generalization target has been reached.

V13 preserved a preregistered null sample: all candidates in its repeated
README-oriented search frames were already in the exclusion corpus, so no
extractor score was produced. V14 moved to previously unseen result-file spaces
and froze 25 eligible documents from 25 new owners with 218 manually annotated
outcomes. Frozen 0.27.0 achieved 1/25 exact documents, 28/218 recall, and 28/58
block precision. This negative result is immutable. It also exposed a protocol
issue: several v14 gold names used a bespoke millisecond ontology rather than
ReproCheck's published duration-in-seconds contract. Later studies must freeze
the public supported ontology before retrieval; v14 is not relabeled or rescored.

V15 froze that ontology before retrieval, sampled 90 new owners, and manually
locked 220 supported outcomes from 30 eligible documents before the only 0.28.0
evaluation. It recovered 145/220 outcomes with 145/224 block precision and made
8/30 documents exact. This is a material gain over earlier broad-file holdouts,
but the preregistered success condition was not met; the negative result remains
immutable and is not replaced by post-inspection parser development.

The 12-case witness benchmark is controlled capability evidence. The separate
30-case source-derived benchmark contains 27 deterministic mutations of three
frozen real experiments and three unchanged controls; it currently contains
zero natural defect cases. Those strata are reported separately and do not
measure natural prevalence or human review time.

Open <http://127.0.0.1:8000> after starting the server.

The server refuses a non-loopback bind unless `--allow-network` is supplied.
That flag is an explicit acknowledgement, not a security layer: network mode
still has no authentication, TLS, or multi-user isolation.

The web interface includes an interactive evidence explorer. Upload experiment
artifacts or click **Show live example**, then select any file, recomputed
metric, report claim, or finding to highlight its complete trace. The inspector
shows source lines, methods, values, relations, and SHA-256 digests. The graph
is rendered locally without executing uploaded Python code, uses no external
JavaScript service, and respects reduced-motion accessibility settings.

The zero-config input accepts either a **project folder** or one **ZIP archive**
with up to 300 files / 100 MB unpacked. ZIP extraction rejects traversal,
symlinks, encrypted members, duplicates, oversized members, and archive bombs
before the audit starts. A bundled `reprocheck.json` supplies exact artifact
roles and audit parameters for its first experiment; otherwise conservative
filename rules identify the report, predictions, metrics, detections, notebook,
and train/test pair. Manual roles and expert parameters are progressively
disclosed and override the manifest only when explicitly supplied.

After every web job, the **Evidence Passport** reports exact claim coverage,
independent recomputation coverage, inspected evidence layers, and a
deterministic next-action list. It deliberately has no opaque AI score and is
derived from, but not inserted into, the signed certificate. The UI also reports
measured backend stage durations rather than animating a synthetic timer.

## One-command project check

Store all experiment inputs in a versioned `reprocheck.json` manifest instead
of maintaining long shell commands:

```json
{
  "schema_version": "reprocheck.project.v1",
  "experiments": [
    {
      "id": "classifier",
      "report": "results/report.md",
      "predictions": "results/predictions.csv",
      "train": "data/train.csv",
      "test": "data/test.csv",
      "label_column": "label",
      "identity_columns": ["sample_id"],
      "text_column": "text",
      "near_method": "hybrid_lexical_v1",
      "near_threshold": 0.8
    }
  ]
}
```

Run and verify the whole project:

```bash
reprocheck check reprocheck.json --output-dir outputs/reprocheck --html
reprocheck verify \
  --certificate outputs/reprocheck/batch-certificate.json \
  --artifact-dir .
```

Paths are resolved relative to the manifest and cannot escape that directory,
including through symlinks. The command validates the manifest before reading
evidence, audits every experiment, writes one normal certificate per experiment,
and then seals a batch certificate that binds the manifest and every child
certificate. Exit code `0` means all experiments passed, `1` means review is
required, and `2` means the input contract is invalid.

Use the same gate in GitHub Actions:

```yaml
- uses: actions/checkout@v7
- uses: nazkari86-lab/reprocheck@v0.16.0
  with:
    manifest: reprocheck.json
    output-dir: outputs/reprocheck
```

The action installs the tagged ReproCheck source, runs the project check, and
fails the job when any experiment needs review or the manifest is invalid.

## CLI audit

```bash
reprocheck audit \
  --report examples/report.md \
  --predictions examples/predictions.csv \
  --train examples/train.csv \
  --test examples/test.csv \
  --label-column label \
  --group-column source_id \
  --identity-columns text \
  --text-column text \
  --near-method hybrid_lexical_v1 \
  --near-threshold 0.8 \
  --artifact model=models/model.bin \
  --artifact environment=requirements.lock \
  --output outputs/audit.json \
  --html outputs/audit.html
```

Verify that a saved certificate satisfies schema v1.2 and that its checksum and
source files have not changed:

```bash
reprocheck verify \
  --certificate outputs/audit.json \
  --artifact-dir examples
```

### Claim-comparison tolerances

Use `--metric-tolerance METRIC=VALUE` when a report mixes quantities with
different units or rounding. Repeat the option to set more than one metric.

```bash
reprocheck audit --report report.md --metrics metrics.json \
  --metric-tolerance box_ap=0.0005 --metric-tolerance runtime_seconds=0.05
```

Tolerances are absolute and use ReproCheck's normalized units. A value of
`0.0005` on a rate equals 0.05 percentage points. An experiment in
`reprocheck.json` can use the same settings with
`"metric_tolerances": {"box_ap": 0.0005, "runtime_seconds": 0.05}`.
Every claim check records its effective tolerance. The global `--tolerance`
still applies to other claims and to conflicts between evidence sources.

## Authenticated signatures

Generate an encrypted Ed25519 key once. The password is read from an
environment variable and is never accepted as a command-line argument:

```bash
export REPROCHECK_KEY_PASSWORD='use-a-long-secret-from-your-password-manager'
reprocheck keygen \
  --private-key reprocheck.private.pem \
  --public-key reprocheck.public.pem
reprocheck sign \
  --certificate outputs/reprocheck/batch-certificate.json \
  --private-key reprocheck.private.pem
```

Keep the private key out of Git. Publish the public key and its displayed
SHA-256 fingerprint through a separate trusted channel. A reviewer verifies
the certificate, all linked artifacts, the signature, and signer key together:

```bash
reprocheck verify-signature \
  --certificate outputs/reprocheck/batch-certificate.json \
  --signature outputs/reprocheck/batch-certificate.json.sig.json \
  --public-key reprocheck.public.pem \
  --artifact-dir .
```

This proves that the exact certificate bytes were signed by the private key
corresponding to the trusted public key. It proves an author's identity only
when that public key or fingerprint was authenticated independently, and it
does not provide a trusted timestamp.

## Input contracts

`predictions.csv`:

```csv
y_true,y_pred
cat,cat
dog,cat
```

For binary probability metrics, add the probability of the explicitly selected
positive class and pass `--positive-label`:

```csv
y_true,y_pred,y_score
disease,disease,0.91
healthy,disease,0.62
healthy,healthy,0.08
```

`metrics.json`:

```json
{"accuracy": 0.91, "f1": 0.89}
```

The detection, project, and certificate contracts are published as JSON Schema:
[`detections-v1.schema.json`](src/reprocheck/schemas/detections-v1.schema.json)
and
[`project-manifest-v1.schema.json`](src/reprocheck/schemas/project-manifest-v1.schema.json),
[`audit-report-v1.2.schema.json`](src/reprocheck/schemas/audit-report-v1.2.schema.json),
and
[`batch-certificate-v1.schema.json`](src/reprocheck/schemas/batch-certificate-v1.schema.json).
Detached signatures follow
[`certificate-signature-v1.schema.json`](src/reprocheck/schemas/certificate-signature-v1.schema.json).
The frozen public-corpus result follows
[`real-study-v2.schema.json`](src/reprocheck/schemas/real-study-v2.schema.json).
The cross-repository challenge outputs follow
[`challenge-study-v1.schema.json`](src/reprocheck/schemas/challenge-study-v1.schema.json)
and
[`challenge-study-v2.schema.json`](src/reprocheck/schemas/challenge-study-v2.schema.json).

Use the parser directly when an audit certificate is not needed:

```python
from reprocheck import extract_claims, extract_table_claims

all_claims = extract_claims(report_text)
table_claims = extract_table_claims(report_text)
```

Use the complete indexed text join directly without creating a certificate:

```python
from reprocheck import find_text_matches

search = find_text_matches(
    train_texts,
    test_texts,
    threshold=0.8,
    method="ordered_tokens_v1",
)
print(search.matches)
print(search.exhaustive_pairs, search.candidate_pairs, search.scored_pairs)
```

Select an exact claim and experiment from a research repository:

```bash
reprocheck audit \
  --report benchmarks/v2/claims_registry.json \
  --report-selector claims.0.claim \
  --metrics benchmarks/v2/tables/metrics_summary.csv \
  --metrics-selector experiment=compact_ablation_sentinel1_2017_2024
```

Train and test files must have headers. By default, all common columns except
the label column form a row identity. `--group-column` additionally checks that
one patient, user, source, or event does not occur in both splits.

## Current scientific boundary

An audit can prove exact overlap relative to the uploaded files and declared
columns. Hybrid and ordered-token matching expand deterministic lexical coverage but cannot
prove that semantic paraphrases, visual duplicates, or every possible
methodological error have been found. A reproduced number can still support a
bad hypothesis; ReproCheck reports computational evidence, not scientific
truth.

The exact guarantee and proposed evaluation protocol are documented in
[`docs/SCIENTIFIC_PROTOCOL.md`](docs/SCIENTIFIC_PROTOCOL.md). Upload safety is
documented in [`SECURITY.md`](SECURITY.md). The component boundary is described
in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Version 0.6 changes are
summarized in [`docs/RELEASE_0.6.md`](docs/RELEASE_0.6.md); the narrow post-holdout
0.7 and 0.8 corrections are documented in
[`docs/RELEASE_0.7.md`](docs/RELEASE_0.7.md) and
[`docs/RELEASE_0.8.md`](docs/RELEASE_0.8.md). Publication metadata changes are
listed in [`docs/RELEASE_0.8.1.md`](docs/RELEASE_0.8.1.md) and
[`docs/RELEASE_0.8.2.md`](docs/RELEASE_0.8.2.md) through
[`docs/RELEASE_0.8.4.md`](docs/RELEASE_0.8.4.md). The manifest-driven project
check is documented in [`docs/RELEASE_0.9.md`](docs/RELEASE_0.9.md). The
authenticated-signature layer is documented in
[`docs/RELEASE_0.10.md`](docs/RELEASE_0.10.md). Release provenance hardening is
documented in [`docs/RELEASE_0.10.1.md`](docs/RELEASE_0.10.1.md). The hybrid
near-duplicate algorithm is documented in
[`docs/RELEASE_0.11.md`](docs/RELEASE_0.11.md). The preregistered PAWS study and
indexed-search API are documented in
[`docs/RELEASE_0.12.md`](docs/RELEASE_0.12.md). Structured claims, probability
evidence, AST data flow, and supply-chain changes are documented in
[`docs/RELEASE_0.13.md`](docs/RELEASE_0.13.md). The explicit evidence graph and
its integrity construction are documented in
[`docs/EVIDENCE_GRAPH.md`](docs/EVIDENCE_GRAPH.md) and
[`docs/RELEASE_0.14.md`](docs/RELEASE_0.14.md), and all reproduction commands
are indexed in [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md). The separate
engineering and scientific evidence gates are stated in
[`docs/SCIENTIFIC_SCORECARD.md`](docs/SCIENTIFIC_SCORECARD.md). The direct
information ablation is reported in
[`docs/EVIDENCE_ABLATION.md`](docs/EVIDENCE_ABLATION.md), and the novelty boundary
against established reproducibility systems is summarized in
[`docs/RELATED_WORK.md`](docs/RELATED_WORK.md). The concise Russian RKNP research
story and defense materials are in
[`docs/RKNP_PROJECT_RU.md`](docs/RKNP_PROJECT_RU.md) and
[`docs/RKNP_DEFENSE_RU.md`](docs/RKNP_DEFENSE_RU.md); authorship and AI assistance
must be recorded honestly using
[`docs/AUTHORSHIP_AND_AI_RU.md`](docs/AUTHORSHIP_AND_AI_RU.md).
The additional integrity, real-corruption, representation, and scalability
studies are reported in
[`docs/EXPANDED_EXPERIMENTS.md`](docs/EXPANDED_EXPERIMENTS.md).
The real-project web workflow and expanded experiment release are summarized in
[`docs/RELEASE_0.16.md`](docs/RELEASE_0.16.md).

## Evidence-layer ablation

The 19-case controlled information ablation compares the same known outcomes
under four evidence levels. Report text alone detects 1/12 injected defects,
claim plus supplied metrics detects 3/12, artifact-aware auditing detects 9/12,
and graph-certified auditing detects 12/12. All four preserve 7/7 negative
controls in the declared matrix.

The paired improvement from supplied metrics to artifact-aware auditing is
significant in this matrix by exact two-sided McNemar (`p = 0.03125`). The final
three-case graph increment has `p = 0.25`, so it demonstrates implemented
integrity coverage but is not presented as statistically conclusive. Run
`make evidence-ablation` for the frozen case matrix and full Wilson intervals.

This controlled result is not an independent blind accuracy estimate. A ready
but deliberately unfilled two-reviewer protocol is under
[`benchmarks/external_review`](benchmarks/external_review); the repository still
records zero completed external reviews until real reviewers freeze responses.

## Frozen real-artifact evidence

The original study includes an exhaustive-within-declared-paths corpus of 60
complete files from pinned MONAI Model Zoo, Hugging Face Transformers, and
TensorFlow Docs commits. ReproCheck 0.5 recovered all 40 annotated supported
claims with 40 TP, 0 FP, and 0 FN. Version 0.6 preserves the same result. The
Wilson 95% lower bound for both precision and recall is 91.24%; 100% is the
observed sample result, not a universal guarantee.

A deliberately simple inline-regex baseline recovered 8/40 claims (20.0%). The
paired mean per-artifact recall improvement was 72.92 percentage points, with a
deterministic paired-bootstrap 95% interval of 56.25 to 87.50 points. A stronger
format-aware baseline with explicit `eval_metrics` and Markdown-table knowledge
also recovered 40/40, so ReproCheck ties rather than beats it on this corpus.

The expanded mutation matrix contains 67 real-file defects and 63 negative
controls. ReproCheck and the format-aware baseline both detected 67/67 defects
and preserved 63/63 equivalent controls. The naive regex detected 8/67 defects
and correctly preserved only 12/63 controls because it omitted most structured
claims. ReproCheck also matched the stored internal risk labels for 7/7 notebooks.

These labels are not independent expert ground truth: 30 claims are derived
from explicit MONAI `eval_metrics` fields, 10 claims have one internal reviewer,
and the notebook labels have one internal reviewer. There are currently zero
independent external annotators and no adjudication. Run the exact frozen study
from a source checkout with `make study`; its corpus hashes, raw result, baseline,
and limitations are under [`benchmarks/real_artifacts`](benchmarks/real_artifacts).

## Cross-repository format challenge

A second corpus was selected only after the 0.5 wheel was frozen and before its
zero-shot evaluation: Detectron2 `MODEL_ZOO.md` plus all 113 MMDetection
`configs/*/README.md` files at pinned commits. It contains 114 artifacts and
1,006 rule-derived AP/AR/PQ table claims. The frozen 0.5 wheel recovered only
18/1,006 claims (1.79% recall; Wilson 95% 1.13%-2.81%), exposing a real format
coverage failure rather than another favorable benchmark.

After that result was inspected, version 0.6 added general Markdown/HTML table
support and recovered 1,006/1,006 frozen labels with 2 strict false positives:
99.80% precision (Wilson 95% 99.28%-99.95%) and 100% recall (Wilson 95%
99.62%-100%). Both extras are valid spelled-out `Average Precision` cells that
the frozen annotation rule omitted; this post-hoc review is recorded separately
and is not used to alter the primary score.

The 0.6 challenge number is a development-set result, not independent evidence
of generalization, because the parser was improved after examining that corpus.
Run `make challenge` for source/result checks and `make challenge-replay` for
byte-identical replay from both stored wheels.

## Preregistered zero-shot holdout

A separate v0.6 holdout was preregistered before downloading file contents and
before running the frozen evaluator. It contains 25 complete files and 313
in-scope AP-family claims from pinned Ultralytics, YOLOv5, DETR, and YOLOX
repositories. The immutable zero-shot result is 297 TP, 67 FP, and 16 FN:
81.59% precision (Wilson 95% 77.29%-85.24%) and 94.89% recall (Wilson 95%
91.86%-96.83%). Twenty-three of 25 files were exact.

Post-hoc review, excluded from primary scoring, identified a frozen metric-label
error responsible for 16 FP plus 16 FN and genuine evaluator over-extraction of
51 size-specific AP cells. This is materially stronger than reporting only the
adapted challenge score, but still uses one internal annotation reviewer and a
computer-vision-heavy corpus. Run `make holdout` for immutable checks and
`make holdout-replay` for a byte-identical clean-wheel replay.

Version 0.7 removes the 51 confirmed size-specific AP over-extractions on this
already-inspected holdout. Against corrected post-hoc metric categories it
produces 313 TP, 0 FP, and 0 FN, but this is explicitly development evidence,
not a second zero-shot score. A new unseen holdout is required to test v0.7.

## Cross-domain v0.7 zero-shot evidence

That new holdout was preregistered against the frozen v0.7 wheel before source
contents were downloaded. Hash-ranked sampling selected 39 complete files from
timm, MMSegmentation, fairseq, and PaddleClas, with 295 independently generated
table labels. Version 0.7 achieved 259 TP, 0 FP, and 36 FN: 100% observed
precision (Wilson 95% 98.54%-100%) and 87.80% recall (Wilson 95%
83.57%-91.05%). It recovered mIoU 249/249 and Accuracy 4/4, but only 6/42
standalone Top-1/Top-5 claims.

All misses are explained by one unseen header gap: v0.7 requires an `accuracy`
token next to Top-1/Top-5. The primary score, preregistration, labels, and result
are immutable and byte-identically replayed by `make holdout-v07`. This broader
holdout remains internally annotated and mIoU-heavy; it is evidence on the
declared corpus, not a universal accuracy claim.

Version 0.8 fixes this discovered Top-K boundary and recovers 295/295 labels
with no extras on the already-inspected corpus. That result is explicitly
post-holdout development evidence. It demonstrates correction of the observed
failure, while the frozen v0.7 zero-shot score remains the generalization
measurement.

External evidence includes YOLO26n/COCO8 detection plus scikit-learn Iris
classification and Diabetes regression. Their raw prediction evidence,
independent reference metrics, split IDs, and manifests are stored under
[`benchmarks/external`](benchmarks/external).
