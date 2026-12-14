# What survives a full review of a benchmark?

ReproCheck 0.34.0 asks whether reviewing a sample can identify which
paired test decisions will agree with a complete exclusion review. A
second stage lets the reviewer settle one open comparison. The first
stage spends a fixed 5% sampling risk. The second can require certainty
over every remaining deletion pattern.

## What the experiment showed

We used the [previously aligned data](../key_audit/README.md) from
[Stanford HELM](https://crfm.stanford.edu/2024/05/01/helm-mmlu.html),
[CAIS MMLU](https://huggingface.co/datasets/cais/mmlu) and the
[Edinburgh MMLU-Redux 2.0 annotations](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0).
See [Gema et al.](https://aclanthology.org/2025.naacl-long.262/) for the
human annotation procedure. The [fixture](fixture.json) contains 42 bit
columns of binary grades, a previous ranking and two lists of flagged
positions. We transformed Redux labels under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
to zero-based indices after alignment. No question or answer text is included.

All labels had already been examined in a preceding study. The
[plan](protocol.json) was recorded at local commit 3ce0c15 before computing
this comparison. This is retrospective reuse of third-party annotations.
No people were recruited. The freeze is local and has no external timestamp.

Of 5,653 questions, 4,493 have at least two different scores. This subset
contains 69 of 106 wrong-key labels and 300 of 368 broader issues. The
other 1,160 questions cannot affect our paired discordances or sign.
The primary design samples 283 questions from the 4,493 without replacement.
The statistic is the number of Holm decisions certified out of 861. Each
row below is the mean of 128 paired simulations. Only the first row was
primary. Percentages refer to the full 5,653, rounded up to whole questions.

| Exclusion policy | Budget | One total bound | Total and directions |
|---|---:|---:|---:|
| Wrong key | 283 | 580.4 | 567.9 |
| Wrong key | 566 | 615.9 | 623.7 |
| Wrong key | 1,131 | 649.0 | 724.4 |
| Any recorded issue | 283 | 353.8 | 458.4 |
| Any recorded issue | 566 | 396.5 | 557.2 |
| Any recorded issue | 1,131 | 451.2 | 614.8 |

The directional method **lost 12.42 decisions on average** on the primary
comparison. It won 16 times and lost 112 times. It spends half of the
risk on many directions, so the total bound is looser. At larger sample
sizes or higher flag prevalence the directional limits can more than
offset that cost. Choose the method before drawing the sample. These
results do not establish a universal budget threshold.

At 283 questions the global method certified 513.9 Holm decisions on
average when sampling all questions and 576.5 when reviewing 70 prioritized
disagreements followed by 213 random disagreements. The primary disagreement
sample reached 580.4. These are descriptive comparisons on the same panel.

**What the certificate misses.** Keeping every original Holm decision
would already agree with 858 of 861 under the wrong-key policy. The three
changed decisions are the hard part. None of the 128 primary samples
certified any of those three. A certificate is permission to leave a
decision alone under the stated model. It does not identify errors
by itself. The same three-count for individual tests concerns other pairs.

For the first seed the random review found three flags with 66 remaining
in the eligible group. The global bound was 116 and protected 664 individual
tests, 601 Holm decisions and 722 signs. Splitting the risk yielded 131,
640, 594 and 705 respectively. The total bound failed in one of the 128
primary draws for each method. Its exact miss probability here is about
1.084% for both methods, computed from all possible sample hit counts.
Different discrete test levels can select the same rejection region.

Across 4,608 valid method evaluations, 124 total caps and one directional
limit were exceeded. We observed zero false certified outcomes. The
evaluations share rows, random seeds and methods. They are not independent
trials, and zero observed mistakes cannot establish zero risk. Another 12
controls deliberately treat a nonrandom selection as random. With the
broad policy and 283 reviews, eight issues were observed and 292 remained.
The invalid global limit was 215. These controls carry no coverage guarantee.

## Why a single draw covers the whole family

1. Freeze all grades, a fixed binary exclusion label for each row, the
   systems, strategy, size and review rule. A fully checked priority list
   may be removed first. Exclude all flagged priority rows from the scores.
   Let N be the number of remaining eligible rows, n the fixed random sample
   size and k the observed flags in that sample. An eligible row is one
   on which the system grades differ, unless explicitly sampling all rows.
2. For a proposed total K, let F(K,k) be the probability of at most k hits
   in a simple random sample of n from N containing K flags.
   Sum C(K,i) C(N-K,n-i) / C(N,n) from the first feasible i up to k.
   Keep the largest K with F(K,k) strictly greater than the allocated risk.
   Subtract k to bound unseen flags. At the true K the probability that
   its discrete CDF is at most the risk is at most that risk. Coupling
   populations by adding flags shows the CDF cannot increase with K.
   The runtime compares integers, including equality cases.
3. In global mode this single bound has risk 1/20. In joint mode use 1/40
   for the total and 1/(80m) for each of the two discordance directions
   of each of m pairs. For a direction, label a sampled row as a hit only
   when it is flagged AND has that orientation. Keep the same N and n.
   The union bound gives 1/40 + 2m/(80m) = 1/20. Overlap is allowed.
4. After removing reviewed flags let a,b count items only the left or
   right system got right. Bound further losses L,R by each side's
   unreviewed support, the global bound and any directional bound.
   The possible count difference lies in [a-b-L, a-b+R]. A sign is
   certified when every value has that sign, with zero a separate outcome.
5. Exact two-sided McNemar p is twice the lower binomial tail at min(a,b)
   with a+b fair trials, capped at one. For a fixed leading side, removing
   a win increases p until a tie, and removing an opposing win decreases p.
   This follows by conditioning on the last fair trial. Minimum p is the
   smaller of p(a-L,b) and p(a,b-R). Maximum p moves the leader toward
   equality as far as allowed. Each extremum spends deletions on at most
   one side. Integer comparisons are made against .05 divided by 1 to m.
6. Re-sort the complete family and run Holm separately on the two endpoint
   vectors. Rejection is monotone in every p-value. For example, Holm
   rejects a hypothesis exactly when every subset containing it has a
   minimum p at most .05 divided by that subset's size. If the endpoint
   decisions agree so does every feasible decision. The two endpoint
   vectors may each be unattainable jointly, which can cause abstentions.
   No additional sampling risk is spent on testing different functions
   of the same simultaneous bounds.

This covers agreement with complete exclusions under accurate fixed
labels. It does not cover repeated drawing, optional stopping, changing
the family or policy after inspection, replacing answer keys, or model
performance on future data. The separate nominal test level .05 gives no
additional assurance of score quality or test assumptions.

## Focused follow-up on a single open decision

This exploratory [plan](followup.plan.json) was recorded after seeing the
main experiment, at local commit 45db905. We used only its first sample
and the global method for wrong keys. Of 861 individual tests, 197
remained open. Each was treated as a separate request starting with the
same 283 reviewed rows.

Ignore remaining questions where the pair agrees. For a currently significant
result, review wins by the leader first. Otherwise review wins by the trailing
system first, with the left column leading in a tie. Freeze that order.
Within each side use original row order. After each prefix, bound the unknown
losses by all unreviewed discordances on each side, with **no** probability
assumption. The feasible sets are nested. Once the two individual-test endpoints
agree, the answer cannot change. Binary search finds the earliest safe prefix
in the simulation. A reviewer in the field can inspect in order and recheck.
No optimum over all possible orders is claimed.

| Additional rows for one pair | Median | Sum across separate requests |
|---|---:|---:|
| Direction first | 464 | 106,746 |
| Original row order | 755 | 148,493 |
| All remaining disagreements | 844 | 165,918 |

Direction first saved rows in 169 pairs, tied in one and cost more in 27.
For the three changed individual decisions it required 1,065 of 1,067,
844 of 844 and 1,229 of 1,230 rows. The reported sums count repeated
work across hypothetical requests. Sharing reviews across pairs changes
the cost. This stage certifies one unadjusted test only. Selection of a
pair need not preserve a population-level significance interpretation.

## Use a private score table

Use a CSV with header item_id followed by 2–64 unique system names and
one row per item, at most 20,000. Scores must be 0 or 1. IDs must be unique,
up to 128 characters starting with a word character, followed by word
characters or dot, colon, slash or hyphen. The example is synthetic.
Run the installed wheel from the source directory. Select global or joint
before drawing. The optional --priority file has one eligible ID per line and
counts against the budget. At least one random review must remain.

```sh
reprocheck review-draw --scores examples/review.csv --budget 8 --method global \
  --policy "Exclude invalid keys" --folder my-review
```

Save plan_sha256 separately before assigning labels. Reviewers use the IDs
in my-review/review.csv to consult the original questions and fill exclude
with 1 for exclusion or 0 for retention. Do not change the plan or scores.
Set DIGEST to the recorded hash. The report contains system names and policy.

```sh
reprocheck review-check --scores examples/review.csv --folder my-review --sha256 "$DIGEST"
```

Keep the review_sha256 from that result as REVIEW. For an open individual
test, the following optional helper creates next.csv. Leave unchecked
exclude fields blank, fill new 0/1 decisions, then repeat the same command.
The queue order and prior review are checked. Keep the chosen queue path
specific to the plan and pair. Stop at reject or retain. Values in the
queue are trusted reviewer input. A digest binds bytes and cannot prove
honest randomization, a unique draw or reviewer accuracy.

```sh
python3 -B -S benchmarks/review_risk/continue_review.py \
  --scores examples/review.csv --folder my-review --sha256 "$DIGEST" \
  --review-sha256 "$REVIEW" --pair A B --queue next.csv
```

## Reproduce the evidence

From the source directory with Python 3.12, the following use only the standard
library and check the stored results byte for byte. Rows of trials.json
align with summary.json series in order. Within a series, each row follows
the fields array and seeds start at 340000. The invalid controls have one
entry. Pair numbers in JSON are zero-based. The demo displays one-based numbers.

```sh
python3 -I -S benchmarks/review_risk/replay.py
python3 -I -S benchmarks/review_risk/followup.py
```

For full-source reproduction use the environment in the
[underlying audit instructions](../key_audit/README.md#recompute).
The following uses the hash-checked raw directory after acquisition.

```sh
python benchmarks/key_audit/screen.py --raw outputs/key-inputs --cache outputs/screen
python benchmarks/review_risk/extract.py --raw outputs/key-inputs --cache outputs/screen
python benchmarks/review_risk/crosscheck.py
python benchmarks/review_risk/verify_followup.py
```

The second implementation uses NumPy matrix products and SciPy CDFs for
all 4,620 series entries, including invalid controls. It compares the recorded
outcome counts and error counts. It also evaluates the exact total-cap miss
probability at each actual flag count. The follow-up verifier evaluates
332,230 prefixes, checking both stopping and agreement with the full test.

## Related methods and provenance

[Wang](https://corescholar.libraries.wright.edu/math/299/) studies exact
hypergeometric intervals. [Waudby-Smith and Ramdas](https://arxiv.org/abs/2006.04347)
study time-uniform alternatives. [Holm](https://www.ime.usp.br/~abe/lista/pdf4R8xPVzCnX.pdf)
gives the step-down procedure. [Kossen et al.](https://proceedings.mlr.press/v139/kossen21a.html)
study sample-efficient model evaluation. Here we combine existing statistical
ideas for exclusion-sensitive paired decisions and test them on public grades.
There is no established priority or first-in-field claim.

Codex (GPT-6) implemented this extension, analysis and documentation.
Two native GPT-6.1-sol checks reviewed the mathematical argument and
reconstructed the first sample with separate code. These are technical
checks within the same project. No independent human replication, measured
review time or student authorship follows from them.
