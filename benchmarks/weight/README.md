# Certifying an ordered top five across scoring rules

A benchmark judge compares a candidate with one reference. Answer order can change the verdict. Reviewing both orders doubles the number of judgments. Can we certify exactly the same first five places as a full review, for every way of weighting decisive outcomes from one to three?

[Russian guide](README-RU.md) · [Protocol](protocol.json) · [Data inventory](sources.json) · [Results](results.json) · [Missing-grade plan](sensitivity.json) · [Additional openings](repair.json)

## Evidence and timeline

The protocol and catalog at local commit `4feb894` precede v2 downloads for this investigation. Model names, the scoring code and v0.1 results were known. The core algorithm and raw file pins are at `2f2ac67`. The secondary sensitivity plan at `3ad2efe` followed inspection of some file flags and an old GPT log, before v2 aggregate scoring. The study script and results were committed together at `c8ea31b`. The subsequent minimum-repair calculation was exploratory. This is local sequencing, with no external registration or blind human trial. AI assistance covered design, proofs, code, checks and interpretation.

The new experiment uses all 54 [Arena-Hard v2.0 judge files](https://huggingface.co/datasets/lmarena-ai/arena-hard-auto/tree/15f3746e21432264ce9b453999bde4f3c946d2e6/data/arena-hard-v2.0/model_judgment) from two judge directories. Their prompts and candidate rosters overlap. The [source paper](https://proceedings.mlr.press/v267/li25h.html) describes the evaluation setting. The [scoring code](https://github.com/Arena-OSS/arena-hard-auto/blob/48e797c1eea94d4307f4fe2af00cc2e21cbfd10f/show_result.py) motivates the endpoint 3. The direct pooled score below is our operational definition. No fitted leaderboard, style adjustment, bootstrap, reference candidate insertion or rounding is used.

There are 40,499 pairs and 40,473 retained pairs. One GPT-4.1 file for Gemini 2.5 Flash has 499 hard tasks. Intersecting UIDs drops one pair from each of the 26 other models. All 27 candidates per group remain, including self-grading when present. Filename and internal model identifiers differ for 18 files (13,500 records, see names in the inventory). The directory and filename identify a row. Judge fields match. For 40,492 pairs parsed prompt sections confirm the reversal. Seven pairs could not be parsed, zero parsed pairs disagreed, and no conflicting parsed task headers were detected at a common UID. All 35 unmapped verdicts are retained as draws. The archive contains the original judgments. Our two-pass counts are counterfactual costs in cells. No new paid model calls were made.

## A certificate

Codes 0 through 4 mean decisive loss, loss, draw, win and decisive win from the candidate's side. The candidate is B then A. The first game is public. A queried cell returns its fixed second-game code. Let n_j count outcomes of code j across both games. For a real weight x in [1,3] the score is

```text
              x n4 + n3 + n2/2
S(x) = --------------------------------
        x (n4 + n0) + n1 + n2 + n3
```

Each denominator is positive. Replacing one unknown by a decisive loss minimizes this fraction, and a decisive win maximizes it. Indeed, given other outcomes with score numerator a and total b, the attainable extrema after adding one vote are a/(b+x) and (a+x)/(b+x), since 0 ≤ a ≤ b and x ≥ 1. Applying the argument repeatedly yields simultaneous bounds L and U. Unknowns in different rows can be completed independently. This is a worst-case statement about fixed unobserved codes.

At a weight x, a group tie is forced only when every member has zero interval width and all scores coincide. Every higher group must strictly beat the next under its lower bound versus their upper bounds. The last group must strictly beat all excluded rows. These conditions also suffice by transitivity. Include the entire group whose first rank is at most five. Its size can carry the list past five.

The algorithm visits rows in descending first-pass score at 3, with lexical ties. It reads lower first-game codes first, breaking ties by SHA-256 of UID. The neutral control uses the digest alone. A row can be skipped if at every weight its maximum lies below five other minima or its interval is disjoint from every competitor. Its possible effect cannot return as intervals shrink. Testing any remaining overlap conservatively can cost extra queries. Optimality of this schedule is not claimed.

Cross-multiplication makes every comparison polynomial at most quadratic. For an unresolved row, test the endpoints and all roots where its upper bound meets another lower bound or conversely. Possible overlap and the condition of fewer than five strictly higher minima form a closed set. A nonempty component therefore contains an endpoint or a tested root. The implementation represents irrational roots algebraically. It compares at every retained cut and in the open intervals between cuts, preserving isolated ties. The separate [verifier](verify.py) reconstructs comparison polynomials from values at 1, 2 and 3 and proves strict positivity on open intervals via endpoints and any interior minimum. It checks exact points separately. This is a second implementation within the project. It verifies sufficiency, independently of the scheduling rule. Without a reference table it cannot authenticate returned grades.

A constructed example in [toy.json](toy.json) has scores (x + 7/2)/(x + 11) and 4x/(7x + 5). Their difference has numerator (3x − 7)(2x − 5) over a positive denominator. A wins at both ends, B wins strictly between 7/3 and 5/2. Another test includes a tangent at 5/2. Neither example is an archival finding.

## Observed costs

All columns count reverse judgments only. First-pass cost equals Full. For each row the last column reports whether the union of both endpoint logs alone certifies every weight. Each panel uses a separate reference and judge combination. Hard uses o3-mini-2025-01-31. Writing uses gemini-2.0-flash-001.

| Judge and task | Full | Neutral | Loss first | At 1 | At 3 | Union | Sufficient |
|---|---:|---:|---:|---:|---:|---:|:---:|
| Gemini 2.5, hard | 13,500 | 6,549 | 5,199 | 4,974 | 5,113 | 5,166 | No |
| GPT-4.1, hard | 13,473 | 7,089 | 6,276 | 4,737 | 6,276 | 6,276 | Yes |
| Gemini 2.5, writing | 6,750 | 2,846 | 2,287 | 2,009 | 2,286 | 2,286 | No |
| GPT-4.1, writing | 6,750 | 2,055 | 1,661 | 1,603 | 1,615 | 1,658 | No |

On the two prespecified hard panels, **11,475 / 26,973** reverse openings save **57.46%** against exhaustive reversal. Both passes cost **38,448 / 53,946**, saving **28.73%**. Against the neutral method (13,638 reverse) the savings are **15.86%** reverse and **5.33%** overall. The sum of the larger endpoint costs per panel is 11,389. The whole curve costs 86 more (+0.76% rounded to two decimals using the exact ratio). Both targets, at least 20% saved against full reverse and no more than 10% overhead against that endpoint comparison, pass. This comparator alone gives no continuum guarantee.

For the GPT-4.1 hard panel, fourth and fifth swap at (−11901 + √528901401)/10860, about 1.021810. Certifying the tie forces both rows to be fully disclosed (998 cells). The other three new panels have a constant ordered prefix. Paradoxically, these three have insufficient endpoint logs. In each, a hidden rival could still tie at an intermediate weight. This describes uncertainty before the extra observations. On the full new tables, the 0.1 grid found every distinct open-region order and missed one isolated tied order. On the five [old judge panels](../swap/README.md), checking only endpoints misses two open-region orders on GPT-4-1106. The 0.1 grid captures all open-region orders and misses seven isolated tied orders across the five. No archive panel showed an isolated tangency.

### How much must be added after pooling?

In every v2 endpoint union, all candidates that appear in the final prefix are already fully revealed. Hold these exact rows fixed. To exclude an outsider, its upper bound must lie strictly below the cutoff throughout the range. For any given number of extra openings, exposing its smallest true codes first minimizes its upper bound simultaneously at all weights. Swapping a known weak loss for a decisive loss keeps the numerator fixed and increases the denominator. Replacing a weak win with a draw or loss decreases the numerator. Replacing a decisive win with a weak win reduces numerator and denominator by the same nonnegative amount. These exchanges never increase the score. The sum of the per-outsider minima is thus the exact offline optimum for this particular starting mask. The proof relies on fully known prefix rows.

The Gemini hard union needs at least **27** additional cells across 14 rivals. The observable loss-first continuation uses **33**. The other minimum/observable pairs are 0/0 on GPT-4.1 hard, 1/1 on Gemini writing, 2/3 on GPT-4.1 writing. The hindsight method can inspect true hidden answers when selecting cells. Its numbers are lower bounds specific to these logs. The exhaustive toy check compares 504 small feasible instances against all subsets.

### Missing grades and scope

For each row i at a fixed x, the best competition rank is 1 plus the count of other minima strictly greater than U_i. The worst is 1 plus the count of other maxima strictly greater than L_i. Both are attainable for that row. Thresholds at ranks one and five determine inclusion. Equal best and worst ranks for every possible member certify the order. The exact crossing points are stored in [results.json](results.json). Reported stable lengths use dyadic approximations for display. They measure a fraction of the chosen interval, with no probabilistic meaning.

All four v2 prefixes survive every replacement of missing grades at every weight. On the v0.1 GPT panel, the published 4,945-entry log suffices over the entire range under the draw convention. After allowing all replacements for nine unmapped grades in the full archive, membership is fixed everywhere, but order is fixed over only **16.65%** of the interval. On legacy Gemini, even membership is uncertain across the entire range. No human preference, fairness, future-run stability, independence across judges or scientific priority is inferred.

## Reproduction

From the repository root, with Python 3.11+.

```sh
B=benchmarks/weight
python3 -B -S "$B/check.py"
python3 -B -S "$B/repair.py"
python3 -I -B -S "$B/verify.py" "$B/panel.json" "$B/report.json" --reverse "$B/reverse.json"
# partial.json instead of report.json prints a valid ambiguity witness and exits 2.
```

With the repository installed, the following checks can use a fresh temporary directory.

```sh
B=benchmarks/weight
D=$(mktemp -d)
make weight-check
reprocheck order-weight --panel "$B/panel.json" --reverse "$B/reverse.json" --save "$D/log.json" > "$D/proof.json"
reprocheck order-weight --panel "$B/panel.json" --session "$D/log.json" --check "$D/proof.json"
reprocheck order-weight --panel "$B/panel.json" --reuse benchmarks/swap/session.json > "$D/reused.json"
python3 -B "$B/study.py" "$D/replay"
cmp "$B/results.json" "$D/replay/results.json"
python3 -B benchmarks/paired_disclosure/weight_reader.py "$D"
```

Omit the reverse file for an interactive request. Continue with `--session`, `--reply MODEL UID CODE` and a fresh `--save` path. A reduced archive is included. To regenerate it from the pinned network sources, run `python3 -B "$B/acquire.py" "$D/cache"` followed by `python3 -B "$B/prepare.py" "$D/cache" "$D/new"`. Compare the two generated JSON files with this folder. The downloader streams around 1.6 GB through curl into memory and saves compact records. A trusted fresh run verifies raw hashes. Cached records should also be checked against the reduced digests in [sources.json](sources.json). [Apache 2.0 license](LICENSE-Arena.txt). Derived data omit answer text.

## Related work

[Soliman et al.](https://cs.uwaterloo.ca/~ilyas/papers/SolimanSIGMOD2011.pdf) study ordered top-k sensitivity with uncertain scoring functions. [Mouratidis and Tang](https://www.vldb.org/pvldb/vol11/p866-mouratidis.pdf) partition weight regions for uncertain top-k queries. [Sui and Tang](https://arxiv.org/abs/2610.14996) study exact top-k selection from few observations. The specific task tested here combines a pooled fractional rule, unknown second-order judgments, exact ties and an ordered prefix for all weights in a closed interval.
