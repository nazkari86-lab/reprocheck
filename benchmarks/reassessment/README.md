# When reproducing the score still leaves the comparison in doubt

A check on the original ImageNet files reproduced **all 102 accuracies** reported
by DS3Lab. One column uses the complete set of integers 0 to 999. The reference
and every other column use 1 to 1000. The release lists this column as
**ResNet 50** on line 59, distinct from its ResNet V1 and V2 columns.

The result below concerns a specific [public data snapshot](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets/imagenet).
It is a diagnostic of that artifact. The original training pipeline, class
dictionary and producer's intent are unverified. Only the source owner can
confirm whether the alternative is the intended one. No estimate here
describes the quality of every model bearing the ResNet name.

## Reproduce the main finding in one command

Run from the repository root or the packaged source directory with Python
3.11 or newer and curl. The script only fetches three pinned data files,
about 41 MB combined. It performs no model inference and needs no images,
NumPy, SciPy, ReproCheck installation or cross-dataset join. Omit --fetch
to use cached inputs.

```sh
python3 -B -I -S benchmarks/reassessment/standalone.py --raw outputs/imagenet --fetch
```

The [independent checker](standalone.py) uses strict headers for these
two specific numeric arrays and independently sums exact binomial tails.
It compares the computed outcomes with the stored records only after the
calculation. The source table has commas inside model names, so the final
comma separates each name from its score.

| Result on the original reference | Published numeric codes | Add one to column 59 only |
|---|---:|---:|
| Correct out of 50,000 | 556 | 37,387 |
| Accuracy | 1.112% | 74.774% |
| Rank out of 102, one plus the number strictly better | 102 | 36 |

The two scoring rules cannot both be correct on any single-label item.
The alternative gains 37,387 hits and loses 556. Net accuracy increases
in 999 of 1,000 original classes and decreases in one. Only 47 predictions
actually contain code 0. Removing those 47 rows would leave the possible
codebook disagreement on the other predictions untouched.

Use the [direct records](results/diagnostic.json) to inspect every one of
the 101 affected pairs. A binary test asks whether a difference is significant.
A directional reading also records which model has more correct predictions.
A reversal here requires opposite leaders and rejection in **both** versions.

| Two-sided exact McNemar threshold | Binary decisions changed | Significant reversals |
|---|---:|---:|
| .05 per pair | 1 | 66 |
| .05 / 5,151, all pairs in one version | 3 | 66 |
| .05 / 10,302, all pairs across both versions | 3 | 66 |

The lone unadjusted status change is against BiT-S R50x1. The counts of
unique correct answers for the two models go from 403 versus 37,272 to
3,187 versus 3,225. A direction check therefore gives a very different
account of the consequences from counting the decisions alone. The
[Bonferroni analysis](results/correction.json) was added after inspecting
the initial effects. These sensitivity analyses do not establish that a
code mapping is correct, remove dependence between items or measure the
change in a published paper's conclusions.

## How the experiment evolved

1. Commit 93cd7ce fixed the [protocol](protocol.json) before downloading
   the predictor matrices or ReaL. Documentation, sample format, file sizes
   and Git blob identifiers were visible. The original question was whether
   the exclusion ranking would transfer from CIFAR to ImageNet.
2. The initial assumption of 0-based codes failed. After inspecting original
   data and overview scores, d66c2bf recorded the [encoding amendment](encoding.json)
   before reading ReaL. The code conflict is an exploratory discovery.
   Its numerical effect on original labels was known before this amendment.
3. Commit ee294d3 froze [24 ranking digests](results/rank.json), covering six
   methods on four panels, before obtaining real.json. The literal score
   remains primary. A second panel changes only the exceptional column.
   A third removes it. No alternative was chosen by its revised-label result.
4. Commit 9075d49 recorded [all transfer results](results/summary.json).
   The [direction analysis](results/directions.json) and multiplicity checks
   followed. These hashes and commits give a local audit trail. There is
   no external timestamp, independent curator or blind human review.

## What a separate source changes

[Google Research ReaL](https://github.com/google-research/reassessed-imagenet/tree/bcd006fe12e929f055e0ec7fe39dbf4d64a6881a)
provides accepted sets indexed by ImageNet validation filename. Of 50,000
sets, 3,163 are empty and 7,443 contain multiple accepted labels. In 4,673
nonempty sets the original class is absent. We use two separate policies.

* **Empty only** discards the 3,163 items with no accepted labels and
  scores the rest using the original label.
* **Full** discards those same items and accepts any label in each remaining
  set. Both models can be correct. Originally wrong predictions can become
  correct. A model cannot be scored under this rule from old correctness
  bits alone.

The [TensorFlow validation metadata](https://github.com/tensorflow/models/tree/f87a58cd96d45de73c9a8330a06b2ab56749a7fa/research/slim/datasets)
maps filenames to classes. We found exactly 50 examples per class.
The [ImageNet-X controls](https://github.com/facebookresearch/imagenetx/tree/df7fd54e8379f916b8fca793069a011ead0164bb/model_predictions/base)
are DINO, ResNet50, SimCLR and ViT. Each has all 50,000 filenames exactly
once. Those four models constitute a separate panel with known IDs.

**DS3Lab has no filename column.** The oracle matches class order. We assume
filename order within each original class. Before seeing revised labels,
the correlation of per-image accuracies between the two panels after
centering within class was 0.81155771. The largest of 19 shuffled controls
was 0.00842269. Both fixed gates passed. No prediction column exactly matches
an ImageNet-X predictor. This evidence supports the alignment without
proving all within-class identities. All DS3Lab results using ReaL are
conditional on that mapping.

Using full ReaL scoring, the exceptional column has 775 versus 38,223
correct out of 46,837 before and after applying the candidate offset.
It gains 37,821 and loses 373 correct predictions. Agreement with the
separate named ResNet50 prediction file increases from 340 to 39,651 of
50,000. The shared name does not establish model equivalence. No class
dictionary was fitted to those data.

### Did exclusion triage transfer?

The fixed budget is the first 5% of unordered pairs rounded up. Compare
each policy with that panel's own original scoring. A change means the
individual two-sided exact McNemar decision crosses .05. It does not count
significant direction reversals. Retain all 102 columns, including repeated
predictions. There are 92 unique columns. Pair outcomes and the panel
variants are dependent.

| Panel | Pairs in queue | Empty only, found / changed | Full, found / changed | Full, log p baseline |
|---|---:|---:|---:|---:|
| Literal codes | 258 | 18 / 18 | 81 / 86 | 82 / 86 |
| Shifted column | 258 | 18 / 18 | 82 / 87 | 83 / 87 |
| Column omitted | 253 | 18 / 18 | 81 / 86 | 81 / 86 |
| Four named models | 1 | 0 changes | 1 / 1 | 1 / 1 |

The amended primary criterion of recovering at least 90% of changed
decisions passes. Precision is 18/258, about 7.0%. The log p, raw score
gap and revision baselines tie the primary result. Absolute p distance
finds 14 and input order finds two. Under full scoring, log p finds one
more change than the proposed method. No superiority is demonstrated.
There is no recall estimate when nothing changes. The four named models
yield only six pairs. This small control has limited discriminatory value.

## Exact proof lengths for revised label sets

Consider a pair of categorical predictions on each item. On the D rows
where the predictions differ, an unrestricted label set may give a left
win, right win or neither. Equal predictions contribute no discordance.
A reviewed row where both answers are accepted, both are rejected or the
row is excluded is neutral. A blank in the CLI represents an unknown set.

Let x, y and z be disclosed left wins, right wins and neutral outcomes.
With r = D − x − y − z, the attainable discordance counts are exactly
(x + u, y + v) for nonnegative integers u + v ≤ r. This includes the
two extremes where one side gets all remaining wins. If binary rejection
is forced throughout, the winning direction must also be constant, since
an intermediate tie cannot reject. No aggregate count of excluded rows
is assumed. This stress model lets hidden labels vary arbitrarily, even
for the anomalous code in the literal panel.

For m discordances, k(m) is the largest minority count satisfying the
two-sided exact threshold, or −1 if none qualifies. Put L = D − z.

* A forced rejection needs at least L − k(L) known wins on the winning
  side. For fixed z, showing opposing wins gives no benefit. The minimum
  size is D − k(L) for the largest feasible L. Search by bisection since
  L − k(L) is nondecreasing.
* A forced nonrejection needs at least k(L)+1 disclosed wins on **each**
  side. The size is D − L + 2(k(L)+1). Check the largest feasible L
  of each parity. Increasing L by two increases k by at most one.
  To see this, for X binomial with L fair trials and independent Y with
  two more, Pr(X+Y ≤ j+1) − Pr(X ≤ j) equals
  (Pr(X=j+1) − Pr(X=j))/4, nonnegative below the central count.
  Therefore a significant j+1 at L+2 implies significant j at L
  whenever j is nonnegative. The initial transition from −1 to 0 also
  obeys the bound.
* For the revision radius, reversing one exclusive win is the strongest
  single change in favor of the opposite side. At six or more discordances
  move the minority count across k(m) by such flips. With fewer than six,
  reaching rejection requires six wins for one side and none for the other,
  impossible when D < 6. [Tests](../../tests/test_rescore.py) compare
  against enumeration of every count histogram through D = 16.

Median proof length under full reassessment is 10,127 for all literal
pairs and 10,608 in the top queue. This measures hindsight disclosure
cost for one comparison, with the score rule and predictions fixed.
It does not measure the time needed to find the proof. The [quantile
verifier](verify_minima.py) enumerates every possible number of neutral
disclosures for all 15,358 panel-pair records. Some are repetitions.
DINO versus ResNet50 in the ID-matched panel goes from 3,640 versus
3,328 exclusive wins to 2,684 versus 2,758. A shortest proof that
the revised result is non-significant contains 10,731 rows.

## Full replay and reuse

Run in a Python 3.12 environment with NumPy 2.5.2 and SciPy 1.18.0.
The replay checks Git blob IDs, file sizes and stored SHA-256 records.
External data stay in the chosen cache. Only derived results are packaged.
Use new paths for CSV exports.

```sh
python3 -B benchmarks/reassessment/replay.py --raw outputs/imagenet --fetch
python3 -B benchmarks/reassessment/diagnostic.py --raw outputs/imagenet --also-revised
python3 -B benchmarks/reassessment/correction.py
python3 -B benchmarks/reassessment/verify_minima.py --raw outputs/imagenet --csv outputs/pair.csv
python3 -B -I -S benchmarks/reassessment/standalone.py --raw outputs/imagenet --csv outputs/codes.csv
reprocheck class-audit --classes 1000 --rows outputs/codes.csv
reprocheck review-rescore --rows outputs/pair.csv
```

The CLI accepts item_id,reference followed by model columns for the
class audit. A complete zero-based vocabulary opposite a complete
one-based vocabulary raises a candidate. Sparse vocabularies, ambiguous
support, noncontiguous dictionaries and arbitrary permutations cannot
be diagnosed this way. Even matching ranges do not prove semantic
agreement. Never deploy a mapping on the basis of a score increase alone.

For review-rescore use the header in [the example](../../examples/reassessment.csv).
Each accepted value is a JSON array of class strings stored inside a CSV
field. An empty array excludes the row. A blank leaves it unknown.

Codex developed this analysis, software and documentation. Native
GPT-6.1-sol checks reviewed the design and separately recomputed the main
transfer and offset results using the ten raw inputs. The finding has
not been validated by the data producers or independent human researchers.
No public priority, user-time reduction or competition outcome is claimed.
