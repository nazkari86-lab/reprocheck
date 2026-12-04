# Paired audit of published corrections

This is a retrospective study of 38 corrected quantities from nine author-merged
third-party pull requests. The protocol fixes the source selection, metric scope,
and comparison tolerances. Every pair contains a claim before the correction,
the authors' amended claim, and a reference from the same aligned artifact.

Five pairs use published evaluation logs. One uses a separate published
benchmark report. The remaining 32 derive their references from per-question
results, scored runs, or recorded feature labels. No incorrect value was
introduced for this study. The report line and the metric's experimental scope
are anchored using the frozen correction labels. The adapter preserves
explicit row and column labels in the comparative results table using
ReproCheck's table reader.

| Evidence and tolerance policy | Pre-correction claims flagged | Corrected claims accepted |
| --- | ---: | ---: |
| Report alone | 0 / 38 | 0 / 38 |
| Aligned evidence, uniform absolute tolerance of 0.005 | 35 / 38 | 25 / 38 |
| Same evidence, tolerance matched to the displayed precision | 38 / 38 | 38 / 38 |

The report-only condition left all 76 claims unverifiable. The same absolute
threshold was too wide for three original differences and too narrow for
13 rounded, corrected values. For example, the original Conditional DETR table
printed 40.9 AP. The published evaluation log and corrected table give 41.1 AP.
The values differ by 0.002 on the normalized scale, within the default tolerance
of 0.005 but outside a half-step at the printed precision.

These cases were selected because a published correction and usable evidence
were available. Several records share the same pull request and reference data.
The scores show the observed effect of matching the tolerance and scope on this
cohort. They do not estimate error prevalence or recall on arbitrary reports.
The study uses reviewed rounding settings. It does not test automatic
identification of a table's intended precision.

## Reproduction

Use Python 3.11 or newer. Start in the extracted contest package, alongside this
experiment archive and the pinned 0.30.7 wheel. The checkout below supplies the
frozen corrections and evidence snapshots at their public revision. The runner
verifies the wheel, input metadata, and source file hashes before scoring.

```sh
PACKAGE="$PWD"
git init reprocheck-audit-replay
cd reprocheck-audit-replay
git remote add origin https://github.com/nazkari86-lab/reprocheck.git
git sparse-checkout set benchmarks/upstream_corrections benchmarks/upstream_discovery_v4
git fetch --depth 1 --filter=blob:none origin 833de950ccf94a831cf9fec1d1919fa68a27695f
git checkout --detach FETCH_HEAD
unzip "$PACKAGE/ReproCheck-Natural-Corrections.zip"
WHEEL="$PACKAGE/reprocheck-0.30.7-py3-none-any.whl"
python3 -m venv .replay-env
.replay-env/bin/python -m pip install "$WHEEL"
PYTHONPATH="$WHEEL:$PWD" .replay-env/bin/python benchmarks/natural_correction_audit/run_pairs.py \
  --wheel "$WHEEL" --output outputs/natural-correction-audit-v1.json
cmp outputs/natural-correction-audit-v1.json benchmarks/natural_correction_audit/result-v1.json
```

The case records include links to upstream pull requests, the source line
numbers and hashes, the reference value, the applicable tolerance, and the
outcome under the three conditions.
