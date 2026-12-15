# Sensitivity of multilingual rankings to shared keys, local overrides and score extraction

**Update in 0.55.0.** The frozen 0.54 files below permit all ten letters for
stress tests. In 48 of 846 examples at least one letter points to an empty
slot. The [populated-slot replay](../errata/README.md) recomputes all
curves and examples with actual choices. All radii remain unchanged. The
current browser and its exports include the real slot masks and corrected
examples. Use the historical JSON files only for the original unconstrained
experiment.

AI-assisted software and verification record for ReproCheck 0.54.0. The analysis replays public data. It has no independent human adjudication, external timestamp or priority claim.

## Observable question

An evaluator is comparing models on the same multiple-choice questions in several languages. Is the observed strict lead guaranteed to survive b corrections to the original keys and d additional corrections to specific language versions? Can a reviewer exhibit and verify the fewest source changes needed to end that lead? Can the result also depend on how an evaluator reads a letter from the same generated text?

These are different interventions. A change to the **key** affects every run on the corresponding question. A change to the **scorer** changes how existing generations are interpreted. A change to the **roster of languages** changes which versions count. The demo presents each as a separate control. There is no model inference and the examples do not assert actual defects.

## Main result

The [local design](protocol.json) at 903bff4 fixed four subjects and six languages, four model runs, the comparison rules and target before fetching the selected traces. The same test item has a common key letter in every language. A source edit replaces it with one letter for every version. Local overrides can then change any individual cells, including those on edited sources. An override affects every model on that cell. Count all exact hits. A tie defeats a strict lead.

For each unordered model pair, orient by the published hit counts. The source radius is the fewest shared edits needed to remove the lead with a given local budget d. At d = floor(1% of question-language cells), **14 of 24** radii exceed a strong conservative comparator that allows an arbitrary different replacement per language in every selected source. The registered target was six. Both calculations optimize the local edits too. Equal counts at baseline give radius zero. Cases share questions and model columns. These are descriptive counts, not independent trials.

| Subject | Questions | Local budget | Shared budget b | Larger radius | Leads surviving both budgets | Survive with independent replacements |
|---|---:|---:|---:|---:|---:|---:|
| Computer science | 410 | 24 | 4 | 4/6 | 4/6 | 3/6 |
| Philosophy | 499 | 29 | 4 | 3/6 | 3/6 | 3/6 |
| Business | 789 | 47 | 7 | 4/6 | 2/6 | 2/6 |
| Economics | 844 | 50 | 8 | 3/6 | 3/6 | 3/6 |

The shared budget is floor(1% of sources). **Only one of 24 conclusions changes at that threshold.** The radius improvement counts at d = 0, 1% and 2% are 19, 14 and 4. The budgets are stress scenarios, without an estimate of real error prevalence. No four-model original first place survives even the 1% local allowance by itself. For the pooled four subjects, Llama has 5,477 hits and Gemma 5,342. The original lead can be removed by 13 shared edits alone or by 68 local overrides alone. That sensitivity is a worst case.

### A falsifiable case

In computer science, Phi-4 mini has 760 hits and Aya 669. After up to four common corrections it takes at least **28** local overrides to remove Phi's lead. With five common corrections the minimum falls to **24**. The stored witness gives 713 versus 714. Under independent replacements within a source, four source edits suffice with the same local allowance. Replay each hypothetical change in the reader. The certificate concerns this pair. Llama leads the full panel.

The two models tied for first in economics have 2,055 hits each. Excluding English, Russian or Chinese yields Gemma in first place. Excluding Spanish or Swahili yields Phi-4 mini. Excluding Arabic yields Llama. None of the six single-language omissions changes the leader set for computer science, philosophy, business or the pooled primary set.

## Scoring follow-up

The [follow-up](format_protocol.json) was locked at 2f608e0 after observing primary scores, invalid counts and configured filters. The four main subjects had already been downloaded. Two further subjects, psychology and other, were added before downloading their generation traces. Their summary files were already available in the original archive. This is a local transfer check on the same models and languages. It is not a blind evaluation.

The archived rule uses a literal language-specific phrase, space, optional opening parenthesis and uppercase letter. [The corresponding lm-evaluation-harness filter](https://github.com/EleutherAI/lm-evaluation-harness/blob/v0.4.11/lm_eval/filters/extraction.py) selects the first regex match by default. The original phrase and filter configuration were verified per slot. Recomputing on the raw text reproduced every archived letter or invalid result. An invalid output remains wrong for every hypothetical key.

The main alternative only revisits invalid outputs. It accepts the configured language marker with case, spacing and punctuation variants, a boxed ASCII choice, or a single uppercase A–J on the final line. All detected candidates must agree. No gold answer enters extraction. The controls relax the exact space alone or require a boundary after the chosen letter. The code in formats.py defines the precise grammar. No rule is asserted to recover intent.

| Split | Outputs | Originally invalid | Extra parsed letters | Extra hits | Strict pair reversals | Tie changes |
|---|---:|---:|---:|---:|---:|---:|
| Four main subjects | 61,008 | 5,696 | 637 | 180 | 0/24 | 1/24 |
| Two added subjects | 41,328 | 1,378 | 67 | 22 | 0/12 | 0/12 |

The economics tie becomes 2,083 for Phi-4 mini against Gemma's unchanged 2,055. The two narrower controls preserve the tie. The registered transfer target of at least one changed status among 12 subject-level pairs **failed**. A search for the most favorable rule per answer would be a different, much less constrained experiment. Here each policy is applied globally. With no local overrides, the first-place holder across every rule can withstand respectively 3, 4 and 5 source changes in computer science, philosophy and business. No strict economics winner is common to the four rules. At the 1% local budget none of the four original panels has such a guarantee. These statements combine the worst rule for each claim with the optimal edit radius, keeping the rules fixed across all items.

## Exact calculation

Fix an observed leader and one rival. A row contributes g = 1[leader correct] − 1[rival correct] to the margin. A dash is an invalid answer and never wins a point. For a given key let M be the sum of g, and T the number of rows where g = 1 and the rival supplied a valid, different letter. Put Z = M − T.

**Local cost.** The minimum number of individual overrides needed to reach a nonpositive margin is

    D(M,Z) = max(0, ceil(M/2), Z).

Each override removes at most two points. At most T overrides can remove two, so r overrides reduce the margin by at most r + T. For sufficiency, first use drop-two positions until enough have been used or they are exhausted. If M − 2T remains positive, there were at least M winner-only hits originally. At least M − T of them remain, and each permits a one-point reduction. This also covers invalid responses. With one four-language item, two leader hits against four invalid rival answers and two other invalid leader answers, M = Z = 2. One override cannot erase that lead.

**Shared budget.** For each item, compute the change in both M and Z from every possible common letter. Each alternative yields a saving pair (a,z). Select at most one alternative per item and at most q items. Minimizing D(M − sum a, Z − sum z) gives the exact smallest required local budget after up to q shared edits. This works even when overrides occur on already modified items. For the conservative comparator, choose each language's rival answer wherever possible. That minimizes both coordinates individually. When the rival is invalid, a letter different from the leader's answer suffices.

**Bounds and attainment.** For each coordinate separately, use the q largest nonnegative best savings over distinct items. Substituting both maxima gives a lower bound on local cost. Evaluate each corresponding actual assignment. When either realizes the bound it certifies optimality. The two maxima need not come from the same assignment. For unresolved cases the implementation keeps a Pareto frontier by source count, dropping a partial state only when another at the same count achieves at least as much in both coordinates. Appending the same suffix preserves this dominance. Taking the best over counts at most q gives the exact cost. The minimum q whose cost is at most d is the source radius. The witness applies the chosen common letters, then selects local changes in descending order of actual gain.

The fast path sorts two lists after computing the item options. The fallback is a multiple-choice dynamic program. With at most L languages per item and q source edits, each coordinate has magnitude O(qL). The number of nondominated states per layer is O(qL) because only one value is kept per integer first coordinate. The implementation also retains paths for reconstruction. Large adversarial tables can require substantially more time and memory than these public panels. Monotonicity permits stopping when zero local changes suffice. If no key can defeat the leader under the stated local budget the reported radius is null. For example, a leader predicting all ten letters once across ten languages always scores exactly one against a rival with all invalid responses on that source. A tie at the outset instead has radius zero and no unique leader.

All recorded empirical curves were certified by the sorting bounds. The fallback did not improve these reported results. For the separate oracle run, nine of 1,200 deliberately difficult synthetic comparisons used the fallback. The simpler two-points-per-override curve differed from the exact curve in 362 of those 1,200 comparisons. Neither frequency estimates real-world incidence.

## Trace provenance

The [MMLU-ProX benchmark](https://aclanthology.org/2025.emnlp-main.79/) supplies parallel questions. The [model output release by gililior](https://huggingface.co/datasets/gililior/mmlu-prox-eval-predictions/tree/7ed529332cc75dfa3700ee35cbfb802d54f779a3) provides the archived runs under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project transforms them into compact choice codes, ID joins, edit records, metrics and checksums. It does not reproduce prompt or generation text. The four models are CohereLabs/aya-expanse-8b, google/gemma-3-4b-it, meta-llama/Llama-3.1-8B-Instruct and microsoft/Phi-4-mini-instruct. The six languages are English, Russian, Spanish, Arabic, Chinese and Swahili.

We verified 144 prediction files and 24 model-language summaries against pinned Git blob or LFS identities and recorded SHA-256 hashes. All 144 original subject accuracies were checked to absolute tolerance 1e-12. Within a subject, every run had the same question_id to (question_id_src, src, answer) map. Text and ten-option hashes were required to match across models within each language. The program uses a **shared letter index**. No semantic equivalence review was performed. Translation defects could also affect model behavior, wording and option order. Relabeling frozen predictions cannot simulate those effects. No prevalence, general model superiority or accuracy improvement is inferred.

Prior research includes [empirical score and prompt changes](https://aclanthology.org/2024.acl-long.744/), [test-label corrections](https://arxiv.org/abs/2103.14749) and [exact robustness under task-score manipulation](https://arxiv.org/html/2605.23628v2#S4). The focus of this code is the joint constraint on a shared letter, optional overrides and invalid answers. The bounded review cannot establish originality.

## Replay and limits

From the repository root, the first check needs only Python 3.11 or later. It verifies the compact inputs, scores, controls and witnesses with a separate implementation. The browser covers the 756 edit sets visible in its controls. The standalone verifier also checks the original primary cases duplicated by the scoring follow-up, giving 846 witness checks across 402 pair records. The number of unique independent comparisons is much smaller.

```sh
python3 -I -S -B benchmarks/translations/verify.py
python3 -B benchmarks/translations/oracle.py
```

The second command needs ReproCheck 0.54.0 installed. It enumerates final keys on all 6,561 two-source, two-language prediction tables over A, B and invalid with initial common key A. C represents any other replacement letter. It also tests a separate source-by-override dynamic program on 600 seeded small panels for both cost models. The full replay below requires curl, an installed package and a new cache folder. The initial and transfer stages share 24 summaries. No remote code is executed.

```sh
D=translation-replay
python3 -B benchmarks/translations/fetch.py "$D"
python3 -B benchmarks/translations/align.py "$D"
python3 -B benchmarks/translations/fetch.py "$D" --transfer
python3 -B benchmarks/translations/align.py "$D" --transfer
python3 -B benchmarks/translations/study.py
python3 -B benchmarks/translations/formats.py "$D"
```

The command order-translations accepts JSON with models, languages and items. An item is [unique ID, correct uppercase letter, list of language strings]. Each string has one character per model in the declared order. Valid choices are A–J and a dash. The command supports 2–12 models, 1–10 languages and 1–3,000 sources. Its check mode recomputes one canonical public audit. Keep the input fixed or independently pin its digest. This is neither authenticated collection nor a privacy mechanism. It does not provide the answer protections of order-winner.

All code, tests and technical interpretation for this increment were produced with AI assistance. The same project supplied both verifier implementations. No independent lab or human evaluation is claimed.
