# External prediction-file audit

This test uses classification and regression files published by the tsml-eval
maintainers. Each file holds a reported metric and the individual predictions
used to calculate it. It tests whether ReproCheck can verify a value from
predictions and identify a controlled change to the same value.

## Locked method

The selected file paths, Git blob hashes, evaluator wheel and decision
tolerances are in `protocol.json`. This selection uses test resample 0 and
excludes ArrowHead and the ROCKET Chinatown run seen during development.
Selection uses names only. Every selected file must be processed. Malformed
inputs are recorded as unresolved and are not silently dropped.

The reference computes accuracy using exact counts and regression mean square
error with 50-digit decimal arithmetic. tsml-eval reports MSE. The audit checks
its square root as RMSE, from the same saved regression predictions. The report
provided to ReproCheck transcribes the aggregate on line 3 of the original file
into a single Markdown metric claim. It supplies no other evidence on that arm.
With the raw-predictions arm, both cases also receive the first two columns of
each prediction data row, unchanged. ReproCheck's result is compared with the
reference using the same fixed tolerances.

Each intact case has one paired controlled change. Accuracy changes by two
percentage points, upward unless that would exceed 100%, and RMSE increases by
5% plus 0.01. No saved prediction is modified. Intact discrepancies, accepted
intact files, missed mutations and false flags are reported separately. Rates
are descriptive because files share a publisher, methods and datasets.

This tests arithmetic verification with available predictions. Because report
claims are transcribed from a fixed format, it does not measure extraction
from arbitrary reports. Mutations do not represent naturally occurring errors.
The experiment is separate from Evidence Trial v19.

[Upstream repository and pinned files](https://github.com/time-series-machine-learning/tsml-eval/tree/363ed1cb3961cac7f89bf5e755d65679ae2ac1ab/tsml_eval/testing/_test_results_files)
[Official CSV format](https://tsml-eval.readthedocs.io/en/stable/examples/results_format.html)

## Result and reproduction

ReproCheck verified all 23 intact metrics and flagged all 23 modified values.
The independent reference matched every verdict. The files contained 9,102
prediction rows across 13 classification and 10 regression runs. No natural
discrepancy was measured in this cohort, and the report-only arm stayed
unverified in all 46 comparisons.

Install the current ReproCheck runtime dependencies. Use the exact 0.30.7 wheel
whose checksum is in the protocol. Original input files are under `sources/`,
so this command needs no network after the wheel and dependencies are present:

```sh
PYTHONPATH=/absolute/path/reprocheck-0.30.7-py3-none-any.whl \
  python benchmarks/external_tsml_eval/run_audit.py \
  --wheel /absolute/path/reprocheck-0.30.7-py3-none-any.whl \
  --output outputs/external-tsml-v1.json
cmp outputs/external-tsml-v1.json benchmarks/external_tsml_eval/result-v1.json
```

See the upstream license alongside the copied result files.
