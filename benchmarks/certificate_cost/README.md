# How many exclusion labels does a reviewer need?

**A short list of sensitive comparisons can still require nearly all the
labels.** In the primary case the first 158 of 3,160 pairs contained all
21 changed decisions. Proving those 158 outcomes simultaneously takes
exactly 8,983 out of 10,000 binary labels in our information model.
A reviewer who has the other 1,017 hidden could never be surprised by
a change. Hide one more, even with perfect foresight in choosing the rows,
and some feasible assignment can change a selected decision.

This is a statement about disclosure on a fixed dataset with trusted
scores. A sender may see all flags and choose the subset. The verifier trusts
the revealed flags, knows the full score table and is given no extra trusted
information about hidden flags. Every subset of the hidden rows can still
be excluded. No side channel such as the choice of row identifiers is
accepted as evidence. The bound concerns the size of a proof in this model.
It does not give the cost of discovering that proof, or the minimum when
probabilistic mistakes, aggregate counts or different evidence are allowed.

## Evidence and chronology

* The [DS3Lab model selection repository](https://github.com/DS3Lab/online-active-model-selection/tree/b56c7386e240f220600b3e1559b47993c8632c91/resources/datasets)
  publishes original CIFAR-10 class labels and per-item predictions.
  We used its cifar10_5592 and cifar10_4070 collections. Each contains
  80 systems. Test instance identities and votes are shared across panels.
  We use publisher order, retain every column and give no independence
  guarantee across systems, pairs or policies.
* [CIFAR-10H](https://github.com/jcpeterson/cifar-10h/tree/389f22d9d300ec71a4c44735d46f550c94b957ab)
  supplies archived judgments and a table of class counts. Its authors
  document the original CIFAR test order. The original labels for every
  non-attention response agree with both DS3Lab oracle vectors at its
  archived index. Labels alone cannot rule out permutations within a class.
  The archive uses the field cifar10_test_test_idx, with test written twice.
* The [main protocol](protocol.json) was saved at local commit 611046a
  before downloading either prediction matrix or vote outcomes. Before
  this, we had inspected source documentation, public accuracy ranges,
  sizes and original label metadata. ReproCheck had already been developed
  on other data, including MMLU. This is a local chronological record
  without a public timestamp or an independent curator.
* The [reconciliation test](reconciliation.json) was added after an
  alignment discrepancy. The alternative ranking baselines and measurement
  of distinct rows were added after seeing the primary results. The
  [joint proof study](shared.plan.json) was defined at 1e444be after
  measuring 9,570 distinct labels in the primary separate requests.
  The linear optimization and integer split were developed afterwards
  to close the remaining gaps. All these extensions are exploratory.

A positive flag means that support for the original class is strictly below
50% in the primary setting or strictly below 80% in a sensitivity analysis.
Respectively 122 and 609 items qualify. This operational definition captures
disagreement. It does not establish incorrect ground truth. All models
lose the same flagged items. No image was generated and no model retrained.

## Results

A change means crossing the .05 threshold of a two-sided exact McNemar
test, with equality treated as rejection. We test each pair separately.
The joint proof preserves this entire vector of individual decisions.
It makes no assertion about Holm-adjusted results, direction or generalization.

| Panel | Required support | Changes among first 158 / all changes | Total cost reduction vs direction first | Minimum labels for first 158 |
|---|---:|---:|---:|---:|
| 5592 | 50% | 21 / 21 | 0.432% | 8,983 |
| 4070 | 50% | 25 / 25 | 0.312% | 9,544 |
| 5592 | 80% | 41 / 44 | 1.655% | 9,026 |
| 4070 | 80% | 59 / 78 | 0.074% | 9,505 |

The ranking uses the minimum number of arbitrary discordant exclusions
that could change the initial test. It uses no vote labels. Ties follow
original pair order. In the primary setting 137 of 158 selected comparisons
did not change. Of the 21 that changed, 10 became significant and 11 lost
significance. The first 32 captured 16 of them. Selecting pairs this way
does not preserve an inferential interpretation after selection.

In further [diagnostics](results/diagnostics.json), ranking by absolute
distance between log p and log .05 matched the four discovery counts at
158. Standard absolute p proximity found 20 of 21 in the primary setting,
and absolute accuracy gap found 13 of 21. The integer distance has an
interpretable unit, but these data show no recall advantage over log p
proximity at the specified cutoff.

The primary endpoint was the **sum of reviews across separate requests**,
with no recycling of reviewed rows between requests. This is distinct from
both individual proof size and the joint proof experiment.

| Rule | Total item checks | Median per pair |
|---|---:|---:|
| Row index | 3,978,499 | 1,038.5 |
| Direction first, previous method | 2,770,770 | 748.5 |
| Adaptive direction, index within each side | 2,764,742 | 748.5 |
| Adaptive direction, model support within each side | 2,758,794 | 743 |
| Minimum proof with labels known | 2,705,208 | 736.5 |

The model-support rule met the primary criterion by a small margin.
It saved 11,976 inspections relative to the previous method, winning in
3,008 pairs, tying in 77 and losing in 75. It still used 53,586 more
checks than the foresight minimum. Among the 21 changed pairs the support
rule cost 51,152 compared with 48,969 for adaptive direction alone.
This adverse subgroup is important. No reviewer time was measured.

In both adaptive rules, provisional scores initially treat all unknown
items as retained. On a provisional rejection, inspect a win of the leader.
Otherwise, inspect a win of the trailing system if the leader could still
reject. Switch sides if only the opposite rejection is still possible.
Stop only when all completions agree. The model-support variant prioritizes
high support for the original class, breaking ties by index. The two
systems in the pair contribute exactly one vote on each disagreement.

## From a paper count to the label table

[Peterson et al., arXiv PDF pages 3–4](https://arxiv.org/pdf/1908.07086)
report 511,400 judgments and 14 removed participants, with a 75% attention
threshold. The public archive contains 2,571 anonymous sessions, each
with 200 ordinary judgments and 10 attention checks. Removing only
attention trials gives 514,200 responses. The resulting votes differ from
the released counts on 2,834 images. Keeping sessions with at least eight
correct attention responses removes 16 sessions. This reproduces **all
100,000 count cells and 511,000 judgments**. The two totals differ by 400.
The published archive may differ from the paper-era files. This observation
does not establish which version the authors analyzed, an error in their
model results or any misconduct.

Restoring any two of the excluded sessions would recover the reported
count. In 29 of the 120 hypothetical choices the primary panel has one
different decision relative to the archive. In 91 it has none. These
possibilities have no implied probabilities. The [stress grid](results/stress.json)
also includes restoring every ordinary trial. No session identifiers or
raw responses are redistributed.

## Why an individual proof is minimum

Let A and B be original counts of wins unique to each system. A reviewed
retention raises a lower bound. A reviewed exclusion reduces an upper
bound. The remaining counts range independently over a rectangle because
the two kinds of disagreements occupy disjoint items. Let D(x,y) denote
a significant win for the left system. On x greater than y it holds when
40 times the sum of C(x+y,i) for i from zero through y is at most 2^(x+y).

D increases in x and decreases in y by the conditional binomial recurrence.
At a fixed positive difference, reducing both x and y by one cannot weaken
the evidence. To see this, add two fair trials to the smaller table.
The new lower tail minus the old is one quarter of the difference between
the masses immediately above and at the old cutoff. The difference is
nonnegative on the relevant side of the centre.

* To force left rejection, reveal x retained left wins and v excluded
  right wins. We need D(x,B-v). At fixed cost x+v, increasing v reduces
  both arguments and preserves rejection. Every feasible cost exceeds B.
  Thus use all available right exclusions and the fewest retained left
  wins that suffice. The reverse case is symmetric. A forced rejection
  cannot switch direction over a connected rectangle without passing a tie.
* To force retention, prevent left rejection with u excluded left wins
  and y retained right wins. Require D(A-u,y) to be false. At fixed u+y,
  increasing y increases both arguments and preserves non-rejection in that
  direction. Use retained right wins until sufficient, then exclusions if
  needed. Independently prevent right rejection in the same way. The two
  certificates refer to disjoint types of realized labels, so costs add.

With partially reviewed data the same argument minimizes over proofs
drawn from known labels only. The CLI returns actual row IDs in such a
proof or suggests the next review. The separate verifier enumerates all
possible exclusion counts in each direction to check the formula.

## Why the joint sizes are exact

For each selected pair, let x,y be the full-review counts, and H the
set of labels to hide. An originally rejected full-review decision must
still reject in the same direction. Orient the winner left. Let u count
hidden retained left wins and v hidden excluded right wins. The worst
case is D(x-u,y+v). The other two kinds of hidden labels cannot weaken
this decision. For a non-rejection, protect both directions. In each
direction let u count hidden excluded left wins and v hidden retained
right wins. Require D(x+u,y-v) to be false. Each adversarial corner is a
valid completion of the whole table for that comparison. A single failing
corner suffices to invalidate a simultaneous guarantee.

The [first construction](results/shared.json) gives a bound from separate
groups and a sufficient mask by greedily hiding rows. Its primary interval
was 8,895 to 8,993 labels. To tighten it, for each direction maximize
c u + d v over valid local count combinations for several nonnegative
integer coefficient pairs. This gives necessary linear inequalities
A z ≤ b, where z is a binary vector indicating hidden rows. These
inequalities may relax the exact constraints.

For any nonnegative integer prices w and scale S of 1,000,000, summing
the inequalities and applying the unit upper bounds gives

    S × number hidden ≤ sum_j w_j b_j + sum_i max(0, S − sum_j w_j A_ji).

A floating-point linear program proposes prices and an ordering for
hiding labels. The published prices are checked as integers. The primary
right-hand side is 1,017,000,147. At most 1,017 labels can be hidden.
The explicit hidden set attains 1,017, and we also check the original
nonlinear conditions on every selected pair. Hence exactly 8,983 labels
suffice and are necessary.

One setting (5592, 80%) had a one-row gap. The supplementary certificate
splits the number hidden in the union of the two adverse groups of
zero-based direction 112 into at most 14 or at least 15. This split was
chosen by inspecting the linear relaxation. Both branches are covered.
Their right-hand sides are 974,905,039 and 959,047,844. Flooring the larger
after division by S gives a maximum of 974 hidden rows, attained by the
published set. [Final exact sizes](results/exact.json) include this split.
The [initial dual report](results/dual.json) preserves the unsplit bound.

The witness files contain row indices to hide and inequality weights.
[Translated terms](results/terms.json) specify rank, direction, coefficients
and integer price, with rank −1 for the branch inequality. The [separate
checker](check_proof.py) reconstructs the row sets, obtains capacities by
independent binary searches on exact tests, accumulates charges with Python
integers, and tests the masks. It never calls an optimizer.

## Reproduction and limitations

From the repository or packaged source directory, use Python 3.12.

```sh
python3 -I -S benchmarks/certificate_cost/verify_offline.py
```

The compact verifier uses only the standard library and independently
checks decisions, minimum sizes, distances, rankings and cost summaries
for 12,640 pair scenarios. It cannot reconstruct the search order, raw
source alignment or shared masks from aggregates. For those checks use the
full replay. It downloads six pinned data files (about 26 MiB) with curl,
checks [SHA-256 digests](sha256.json), reads NumPy with pickle disabled
and streams the CSV without extracting an archive to disk.

```sh
python3 -m venv .venv-vision
. .venv-vision/bin/activate
python -m pip install numpy==2.5.2 scipy==1.18.0
python benchmarks/certificate_cost/replay.py --raw outputs/vision --fetch
python benchmarks/certificate_cost/check_proof.py --raw outputs/vision
```

For local cached data omit --fetch. The full replay checks the stored
outputs and the integer certificates. To explore regenerating candidate
prices use dual.py with --solve and the same --raw path in a separate
copy. Different numerical solvers may select different optimal masks
or prices. The script compares to the published bytes and refuses to
replace them. Reproducing the minimum needs only a valid feasible set
and a matching upper bound on the number hidden.

These designs are related to [stochastic Boolean function evaluation](https://arxiv.org/abs/2111.08793)
and [active testing](https://proceedings.mlr.press/v139/kossen21a.html).
We claim no first-in-field priority. Labels and predictions were produced
by outside researchers. This analysis and its software were produced by
Codex (GPT-6). Two technical checks by GPT-6.1-sol examined alternate
sources and independently reconstructed the primary decisions, minima
and five search examples. No independent human replication, student
authorship or contest assessment is established.
