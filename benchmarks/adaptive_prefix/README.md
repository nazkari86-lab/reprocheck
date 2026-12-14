# What can the decision to withhold a rank reveal?

Technical record for ReproCheck 0.47.0, with substantial AI assistance.
This is a retrospective simulation using published classifier predictions.
No live competition, human subjects experiment or private dataset was used.

## Data boundary

The [UCR catalogue](https://cs.ucr.edu/~eamonn/time_series_data_2018/)
and the [HIVE-COTE 2.0 result archive](https://www.timeseriesclassification.com/HC2.php)
identify the task universe and per-case predictions. See the
[archive paper](https://link.springer.com/article/10.1007/s10994-021-06057-9)
and [result layout](https://www.timeseriesclassification.com/resultsFile.php).
The original authors did not conduct this experiment.

* At local commit `db14034`, [rules and sources](protocol.json) fixed the
  original univariate testFold0, the four methods BOSS, ROCKET, STC and
  TSF, and all 38 eligible tasks. Names, test sizes and the ZIP directory
  were visible. Of the 40 exact binary name matches, Chinatown and
  ItalyPowerDemand had appeared in a previous tsml-eval audit.
* [Acquisition](fetch.py) reads the pinned central directory and only
  152 registered CSV members by HTTP range. Each length, path, CRC and
  [SHA-256](inputs.json) is checked. [Panels](panels.py) use only the
  prediction column and public task sizes. Sorted SHA-256 indices are
  dealt cyclically into ceil(n/32) groups. The 883 resulting panels
  contain 27,708 rows, of which 4,222 have differing predictions. No row
  repeats within a task. Panels share trained classifiers. Related tasks
  may also share examples.
* Local commit `397af15` fixed the [public policy digests](forecast.json)
  before using the truth column. The prediction extractor had access to
  files containing both columns. These commits are an audit trail, not
  a trusted external timestamp or a double-blind trial.
* [Scoring](score.py) matched every length and ordered truth vector across
  the four files per task and reproduced all 152 reported accuracies
  within 1e-7. Ordering is positional. Reordering rows with the same
  label may escape detection. The first [results](observed.json) at
  `c2c9f6b` include the missed target. No substitution or exclusion was
  needed.
* The [pooling specification](pool.json) at `74bcb9f` followed inspection
  of the primary results. Its [measurements](pool-results.json) reuse
  the same tasks. The extension is exploratory. The browser opens the
  fourteenth FordB panel, selected afterwards as a short illustration.

## Mechanism and threat model

A reader knows the full binary prediction matrix and the deterministic
rule for publishing places. Each possible binary truth vector determines
the hit totals and one ranking. A model's rank is the number of strictly
better models. At depth k the published vector clips each rank to k.
The number k itself is observable, even at k=0. Ties at the boundary
are included. The vector and k together form the transcript.

For a given rule, the observer considers **all and only keys that would
produce that transcript under the rule**. Merely testing the displayed
places can overstate this set. Relevant precedents are the refusal problem
in [Simulatable Auditing](https://theory.stanford.edu/~nmishra/SimulatableAuditing.pdf),
the [minimality effect](https://www.cse.ust.hk/~raywong/paper/vldb07-cred.pdf)
and algorithm-aware conditioning in
[Transparent Anonymization, section 2.2](https://arxiv.org/pdf/1003.5080).
This work applies that principle to finite tied rankings. It makes no
priority claim. The [Ladder](https://proceedings.mlr.press/v37/blum15.html)
addresses a different objective involving adaptive submissions.

The support test accepts a transcript if each row still admits both
labels. In the stricter test, the posterior probability of each label
at every row must also be at least half its prior value. This is checked
under two fixed product priors. One is uniform, the other weights each
candidate by one plus its number of model votes. Neither describes a
validated human observer.

Pair coverage counts pairs where at least one model has rank below k,
including ties. Four models have six pairs. A listed pair may already be
inferable. We average panel fractions within task, then weight the 38
tasks equally. The different counts of forced labels and changes to guesses
are pooled over rows. A pair is always evaluated within its short panel.
There are no claims about the full UCR test ranking.

## First comparison

Fixed selects the largest common depth where every possible transcript
passes. Local chooses the longest acceptable isolated prefix for each
full ranking. Tree continues only when all possible next prefixes pass,
using just the public table and the previously disclosed prefix. Every
Tree stop includes the whole set of keys reaching that prefix. All
policies, including Local, are audited again after grouping keys by their
actual transcript.

| Rule | Mean pair coverage | Panels with some possible failure | Observed failing panels | Forced rows observed |
|---|---:|---:|---:|---:|
| Silence | 0% | 0 | 0 | 0 |
| Full | 100% | 609 | 426 | 1,083 |
| Fixed | 43.27% | 0 | 0 | 0 |
| Local | 57.91% | 244 | 21 | 48 |
| Tree | 45.00% | 0 | 0 | 0 |
| Pool, exploratory | 54.86% | 0 | 0 | 0 |

The first registered test is positive. Local forced 48 labels on 21
panels from ten tasks. The second misses its threshold. Tree improved
mean coverage by **1.73 percentage points** over Fixed, below the five
points specified in advance. No p-values or independence claims.

In FordB/13, nine of 31 rows have differing predictions. BOSS followed
by STC leaves 42 assignments on those nine rows. With Local, 36 assignments
would have produced a different length. Only six survive and five bits
agree across all six. With Pool the same places are emitted for all 42
assignments and no individual bit is forced. The other 22 rows contribute
a common factor of 2^22. Compare the rules separately. Observing both
would give a new transcript.

## Later extension and scope of optimality

At each node allow a deterministic one-step lookahead. The rule may
stop at the parent for a subset of entire next-child branches. Every
other child recurses and can never again emit the parent. For this
specific policy class the objective is the expected number of visible
pairs under the vote prior. It uses only the public predictions.

1. Passing sets are closed under disjoint union. For support retain both
   witnesses. For a floor, add the inequalities
   P(S and label) >= P(S) P(label)/2 for disjoint S under each prior.
   An unsafe child therefore cannot partition into only safe outputs.
   It must be included in the parent stop group.
2. Let V(c) be a passing child's optimum using unconditional masses
   and r the parent's number of shown pairs. Adding c to the stop
   group costs V(c) minus P(c)r. This is nonnegative because the child
   can stop itself and coverage cannot decrease on refinement.
3. If the mandatory union already passes, add nothing. Otherwise a
   single passing sibling supplies both witnesses on every row under
   the support rule. Take one of minimum cost. Under the stronger
   floor, test all potentially cheaper subsets of passing siblings.
   Taking all siblings always recovers a passing parent.
4. Backward induction maximizes the objective within this class. Equal
   losses can yield multiple optima. Ties prefer fewer added children,
   then lexicographic order. This does not optimize arbitrary partitions,
   randomized mechanisms or observed performance. Wherever Tree
   continues all children pass, so this implementation also continues.
   Pool can gain positions below a Tree stop.

Pool improved coverage by 11.59 percentage points over Fixed on the
same data. It gained comparisons in 162 panels across 22 tasks, with
no observed or feasible forced rows. The stricter floor reduced its
coverage to 21.39%, compared with 18.83% for Fixed and Tree. Under that
floor Local failed on two panels and 13 rows without forcing a label.

## Ambiguity is weaker than confidentiality

| Support rule | Change in hits with half credit | Range with per-row tie choices | Mean Brier loss reduction |
|---|---:|---:|---:|
| Full | +618 | +47 to +1189 | 0.015130 |
| Fixed | +247.5 | −2 to +497 | 0.004380 |
| Local | +399.5 | −88 to +887 | 0.008243 |
| Tree | +243.5 | −6 to +493 | 0.004595 |
| Pool | +392 | −93 to +877 | 0.007853 |

The comparison uses vote-prior marginal guesses before and after one
release. The range assigns either deterministic label at ties, reusing
it on the same row before and after. It is a sensitivity envelope, not
a confidence interval or a strategy available before seeing truth.
Support prevents logical identification in the specified model. It does
not prevent improved guesses, learning joint properties, combining
reports or conditioning on other information. Even the floor controls
only these priors. There is no differential privacy guarantee, proof
of honest labels, cryptographic authentication or live field trial.

## How to check

With Python 3.11+ on macOS or Linux, run in this directory. The short
check needs no installed project or network.

```sh
python3 -B -S verify.py
```

[Anonymous counts](patterns.json) complement each row and its label
when its first prediction is one, preserving all hit counts, and remove
original identifiers. Each panel is an 8 by 2 table. [The certificate](certificate.json)
gives one stopping depth per attainable full order in lexicographic
order, first for support and then for the half floor. [The checker](verify.py)
reconstructs integer masses and first moments via a separate
[grouped binomial implementation](reference.py). It checks that whole
next-child branches agree on stopping, regroups actual outputs, tests
both constraints and compares the submitted value with an independent
subset optimization. It rejects a feasible but wasteful all-silent rule
and an inadmissible full disclosure on FordB/13. The grouped counter
was developed by a separate AI reviewer using only public predictions.
The coordinator wrote the pooling verifier. It is not a human audit.

With the packaged wheel installed the following also reruns the primary
implementation offline.

```sh
python -B pool_audit.py
python -B certificate.py
```

To repeat acquisition and the full trace, the first step needs curl,
network access and a source host supporting byte ranges. Downloaded
files remain in a separate folder. Original data and predictions retain
their authors' terms.

```sh
D=$(mktemp -d)
python -B fetch.py "$D/raw"
python -B panels.py "$D/raw" "$D/public.json"
python -B forecast.py "$D/public.json" --compare "$D/out.json"
python -B -I -S reference.py "$D/public.json" "$D/ref.json"
cmp "$D/out.json" "$D/ref.json"
python -B score.py "$D/raw"
python -B pool_audit.py --raw "$D/raw"
```

Run the optional [browser check](smoke.py) with Playwright installed
and paths to the extracted package root, an existing screenshot directory
and a Chromium executable. The browser recomputes the support study and
checks all five headline totals from the anonymous counts.

```sh
python3 smoke.py "$PACKAGE" --snapshots "$D" --chromium "$CHROMIUM"
```

## Transfer to different tasks and models

The [transfer lock](transfer.json) at local commit `664e090` predates retrieval
of the next 48 input files. It uses a different set of twelve task names
and four different archived classifiers. The source archive and methodology
are shared. These are three-class tasks converted to a binary indicator
for class ID 0 versus the other classes. The rankings were computed on
that indicator. They do not represent original multiclass performance.
Class 0 is an archive convention with no shared semantic interpretation.
No threshold, class or method was chosen using these prediction outcomes.

[Input digests](transfer-inputs.json) and [forecast digests](transfer-forecast.json)
were fixed at `9b939fc` before checking the truth column. All 48 original
multiclass accuracies and ordered label vectors matched, with the same
positional caveat as above. The [results](transfer-results.json) at
`f58cdf7` cover 15,229 rows and 480 panels, with 4,308 attainable orders.
The [separate checker](verify_transfer.py) reuses the grouped counter on
[folded counts and policy digits](transfer-counts.json), checks the
optimum and reconstructs every per-task result including the tie ranges.

| Method | Mean pair coverage | Observed forced labels | Extra hits with half credit | Tie envelope |
|---|---:|---:|---:|---:|
| Full | 100.00% | 565 | 357 | 155 to 559 |
| Local | 53.34% | 13 | 183 | 38 to 328 |
| Fixed | 44.47% | 0 | 75.5 | −1 to 152 |
| Tree | 46.18% | 0 | 79.5 | 3 to 156 |
| Pool | 51.36% | 0 | 182 | 38 to 326 |

Pool passes the new two-part criterion. All attainable outputs retain
both alternatives for each label. The macro increase over Fixed is
3199/46440, or 6.89 percentage points, above five points. Six tasks
improve and six tie. The +182 hits are compared with withholding the
ranking, using the same per-row vote prior. Even the lower tie endpoint
is positive. This is a loss of information about individual labels
under a probabilistic measure, despite an absence of forced labels.
The hard support test cannot be substituted for confidentiality.
The transfer does not change the first outcome on the original 38 tasks.

From this directory run the first command offline without the application.
The remaining commands need the installed wheel. The second uses the
registered archive, optionally reusing the first study's cache.

```sh
python3 -B -S verify_transfer.py
D=$(mktemp -d)
python -B transfer.py "$D/raw" --fetch
python -B score_transfer.py "$D/raw"
```
