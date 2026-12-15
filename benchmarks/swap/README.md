# What can we skip on the second pass?

A judge compares each candidate response with one reference. Reversing the order can change the verdict. Recover the **ordered first five**, preserving every tie through fifth place, for the exact weighted mean of both orders. All first judgments are known. The judge's reverse responses are fixed but hidden. Each opening costs one, regardless of token count. This is an offline replay of a possible query procedure.

## What was fixed when

* [0cc9f22](protocol.json) records the target before downloading the full files. We had seen catalog metadata, scoring code and one example pair. The scheduling code was fixed in a6f74cc. [Missing scores and stress tests](sensitivity.json) followed after seeing some per-file flags but before aggregate scores. The first study script is in 322b800.
* The first GPT replay revealed that a simpler ordering did just as well. [0eb7146](peer_plan.json) added the peer tie-break after that observation and before any transfer costs. Four other judge panels test this follow-up. They share prompts and some candidates. This is a local version history, with no external preregistration, independent human trial or hidden benchmark.
* The global modal set of 500 UIDs was selected by code before transfer scoring. That code rejected three unfamiliar UIDs in Opus. [5258ef8](alignment.json) kept the original global rule and added two diagnostics before transfer scoring. The full source inventory is in [sources.json](sources.json).
* AI assistance covered design, algorithms, implementation, experiments and interpretation. This is technical documentation. Performance on future model runs and novelty are unestablished.

## Results

Each number counts **additional** games. The first pass costs the Full column in all cases. Each judge row has its own candidate set. Compare methods within a row. The same top five and ties were recovered in every main replay.

| Judge directory | Models | Full | Cycle | Neutral | Loss first | Sided | Peers | Log min | Full-data min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GPT-4-1106 | 68 | 34000 | 33938 | 6205 | 4945 | 4945 | 4847 | 4615 | 3949 |
| Claude 3.5 Sonnet | 14 | 7000 | 6993 | 4765 | 4397 | 4397 | 4395 | 4250 | 4100 |
| Claude 3 Opus | 7 | 3500 | 3446 | 3473 | 3467 | 3464 | 3468 | 3025 | 3017 |
| Gemini 1.5 Pro | 23 | 11500 | 11377 | 8672 | 8450 | 8450 | 8387 | 8308 | 7772 |
| Llama 3 70B | 20 | 10000 | 9905 | 7613 | 7080 | 7080 | 7098 | 6726 | 6281 |
| Sum | 132 | 66000 | 65659 | 30728 | 28339 | 28336 | 28195 | 26924 | 25119 |

The primary target passed. Sided used 20.31% fewer reverse judgments than Neutral on GPT and 85.46% fewer than Full. All four transfer counts improved on Neutral, although by just nine calls on Opus. Sided also beat the ten additional Neutral hash orderings in each panel. Cycle beat Sided on the seven-model Opus panel. Including first-pass cost, Sided saves **28.53%** versus doing both passes everywhere, or **2.47%** versus Neutral. Full reversal is a useful cost reference but a weak competitive benchmark.

Sided saved just three more calls than Loss first in total. Peers improved on Loss first in two of four transfer panels, reducing 23,394 to 23,348 (0.20%). Its secondary target of three wins and 2% pooled savings failed. The procedures are heuristics. Minimum publication after seeing the full table can cost less than any tested online schedule.

### What could change the conclusion?

The first pass alone yielded a different ordered prefix in four panels. On GPT the October Claude 3.5 Sonnet entry moved from fifth to third. Using equal weights reduced Sided to 4,208. Starting with the reverse game instead required 6,385. Top one and top ten took 808 and 9,186 respectively. Keeping the four incomplete GPT candidates with absent games as ties used 4,963 of 36,000. This last diagnostic changes the evaluated roster.

The Opus judge folder contains 21 other complete candidates on a distinct set of 500 UIDs. Sided versus Neutral took 7,304 versus 7,743 there and 8,942 versus 9,599 on all 28 complete candidates at the 497 common UIDs. These additional results have no weight in the primary test. The all-file padding diagnostic uses the judge's own UID union, 503 for Opus, 500 elsewhere. The sparsest Gemini file has just seven pairs. Treat padded scores as a stress test.

A null or unmapped verdict is a tie by the specified rule. For each model let p/d be its full integer ratio and m the number of those ties. Replacing them independently gives attainable endpoints (p−m)/(d+4m) and (p+5m)/(d+4m). To find the best competition rank, maximize this row and minimize all others. Reverse those choices for the worst rank. The calculation requires seeing the missing counts after full retrieval. See [uncertainty.json](uncertainty.json).

| Judge | Missing or unmapped | Same members for every replacement | Same order |
|---|---:|---|---|
| GPT | 9 | yes | no |
| Sonnet | 33 | yes | no |
| Opus | 10 | yes | yes |
| Gemini | 1141 | no | no |
| Llama | 4 | yes | yes |

On GPT one missing Athene-V2 judgment scored as a decisive loss instead of a tie puts it below Llama 3.1 Nemotron 70B. The total range is third through fifth. An exact verification **under the tie convention** cannot resolve this separate uncertainty.

## Inputs and attribution

[Li et al., From Live Data to High-Quality Benchmarks](https://arxiv.org/abs/2406.11939) and the [pinned Arena-Hard-Auto v0.1 archive](https://huggingface.co/datasets/lmarena-ai/arena-hard-auto/tree/15f3746e21432264ce9b453999bde4f3c946d2e6/data/arena-hard-v0.1/model_judgment) supplied 162 candidate files with 80,488 pairs. The dataset card identifies Apache 2.0. See [license](LICENSE-Arena.txt). This release transforms judgments into categorical codes, groups them by exact UID, imputes unknown labels, computes summaries and discards all dialogue text. Source hashes bind the downloaded bytes. The cache binds their stripped records. Hashes do not authenticate a judge.

The common panel has 132 candidate-by-judge rows and 66,000 pairs. The reference is gpt-4-0314. The archive includes actual rows comparing the reference with itself on some panels. No extra 50% baseline or self-judge exclusion is added. We used the directory name for each judge. All 25 Gemini files differ in judge metadata from that directory name. A sampled entry names gemini-1.5-pro-api-preview in the gemini-1.5-pro-api-0514 folder. Exact model identity is unverified. The text check found no unparsed or unequal swaps within pairs. UID alignment across models does not prove semantic equivalence.

The [upstream scoring code](https://github.com/Arena-OSS/arena-hard-auto/blob/48e797c1eea94d4307f4fe2af00cc2e21cbfd10f/show_result.py) motivates orientation and the strong weight. We measure a deterministic ratio for a defined roster. The upstream approach includes different missing handling and may use bootstrap, style control and rounding. None of these results purport to reconstruct an official leaderboard. Swapped differences can include sampling noise. No call was made to a live judge.

Balanced-order evaluation predates this experiment, e.g. [Wang et al.](https://arxiv.org/abs/2305.17926). [Sui and Tang](https://arxiv.org/abs/2610.14996) separate predictive scheduling from exact selection under independent feasible sets. Their one-cut membership test with fixed tie breaking is closely related. Here we retain the entire sequence of tied ranks, handle the denominator changes of decisive verdicts and optimize disclosure on a discrete alphabet. These distinctions do not establish priority.

## Score and query rule

Panel JSON contains distinct uids, first (model IDs to equal-length strings), weight (3 or 1) and top. A reverse table contains second and panel_sha256. Digits 0,1,2,3,4 mean strong loss, loss, draw, win, strong win from the candidate's point of view. Candidate is B in game 0 and A in game 1. The points and denominators are (0,2w), (0,2), (1,2), (2,2), (2w,2w). Allowed IDs start with an ASCII letter or digit and contain up to 96 ASCII letters, digits, underscores, periods, colons, plus signs, slashes or hyphens. Use 2–150 models and 1–2000 questions. The panel digest is SHA-256 of sorted compact ASCII JSON plus LF.

For known totals p,d and t unopened reverse games, the attainable extremes are p/(d+2wt) and (p+2wt)/(d+2wt). Replacing a hidden outcome by a strong loss adds the maximum possible denominator at zero points. Complement points to prove the upper endpoint. Different rows can attain these extremes simultaneously. No probability model is required.

Sort rows by first score then ID. Within each row Neutral uses SHA-256 of the UID. Loss first orders codes ascending, Sided reverses this priority in the provisional first k, and Peers sorts ascending with the sum of first codes across models as a secondary key. SHA order resolves remaining ties. Cycle visits all rows alphabetically for each UID in hash order and stops at the first sufficient prefix without elimination.

A row strictly below the kth largest lower bound is excluded. Otherwise a nonconstant row is relevant while its interval overlaps another viable interval. A singleton equality affects a tie. Bounds only tighten. A skipped row cannot become unresolved later. Equivalently, start with all rows at their lowest scores and raise one at a time to its highest. If any ordered prefix changes these are concrete feasible witnesses. If none changes, no outsider can reach the cutoff, no lower group can catch the one above it and no selected tie can split. This proves sufficiency and necessity without assuming that every intermediate rational is attainable.

## Exact minimum evidence after the audit

A proof can retain only the queried games, or use any known game in the full-data calculation. Unavailable cells remain unknown. For one row let p,d be the known point sum and the denominator with all initially unknown games treated as strong losses. With t such games, hide another h, of which q are ordinary, with v actual points in all newly hidden cells. The new interval is

    [(p-v) / D, (p-v+2w(t+h)) / D]      D = d + (2w-2)q.

For a fixed ceiling on the upper bound and fixed h,q, minimize v satisfying the strict inequality. The number of hidden strong wins must respect availability and allow the target even with the maximum feasible weak sum. Try that minimum number. With that many strong wins fixed, the selected q weak entries contribute all integers between their minimum and maximum sums if at least one draw is available, otherwise only even integers. To see this, vary the number of selected wins. At each count the draw count is an integer interval. Consecutive feasible win counts touch or give adjacent sums when at least one draw exists. With no draw, strong wins also contribute even points. Adding another strong win cannot improve the minimum. The code constructs the witnessing counts explicitly.

Process selected groups from highest to lowest. At fixed total omissions, only the largest achievable lower endpoint of the last processed group is needed for all future rows. Discard dominated states. A tied selected group requires complete disclosure of all its rows because their changes are independently possible. Each next group must remain strictly below the previous lower endpoint. For each outsider minimize its upper endpoint at fixed omission count by hiding the strongest wins first. This follows by comparing each digit's contribution to points minus a fixed cutoff times denominator. The ordering is monotone for every cutoff in [0,1]. Optimize across retained states and reconstruct a mask. Full data are a relaxation of access during a live session. There is no general guarantee of attaining this minimum online.

## Reproduction

From the repository root with ReproCheck installed, run in a fresh output directory. Cache entries contain reductions. Use an empty cache to redownload from the pinned revision. No prompt text is required for reduced-data replay.

```sh
B=benchmarks/swap
python3 -B -S "$B/small.py"
python3 -B -S "$B/replay.py"
python3 -I -B -S "$B/verify.py" "$B/panel.json" "$B/disclosed.json" --reverse "$B/reverse.json"
python3 -B "$B/fetch.py" /tmp/rc-swap-raw
python3 -B "$B/prepare.py" /tmp/rc-swap-raw /tmp/rc-swap-output
python3 -B "$B/study.py" /tmp/rc-swap-output
python3 -B -S "$B/replay.py" /tmp/rc-swap-output /tmp/rc-swap-output/uncertainty.json
for file in sources data results panel reverse uncertainty disclosed hindsight; do
  cmp "$B/$file.json" "/tmp/rc-swap-output/$file.json"
done
```

The API for interactive use is `reprocheck order-swap --panel panel.json`. Supply `--reply MODEL UID CODE --save next.json` for the requested game, then resume with `--session next.json`. Use a fresh save path each time. The optional policies are sided, loss, neutral and peers. The replay library passes only requested cells to the scheduler. Complete input validation and the interactive file itself have access to both passes. The CLI checks transcript order. The portable verifier checks sufficiency regardless of order, compares to the reference only when given one and exits 2 with a witness if incomplete.

The portable replay uses separate integer comparisons and binary search per model. It verifies every observed last-step counterexample and recalculates both minima via the same oracle. Small checks compare the oracle with enumeration on 11,076 row constraints and 840 board instances including restricted logs. The production test covers all 125 completions of five one-cell three-model patterns at k=1,2,3. Counts of replayed scenarios are not independent empirical trials.
