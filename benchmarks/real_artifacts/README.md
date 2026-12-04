# Frozen real-artifact corpus

This corpus evaluates ReproCheck on complete files from three official public
repositories at immutable commits. Selection is exhaustive inside each declared
path pattern rather than based on whether ReproCheck succeeds:

- all 35 MONAI Model Zoo `models/*/configs/metadata.json` files;
- all 18 Hugging Face Transformers `examples/pytorch/**/README.md` files;
- all 7 TensorFlow Docs `site/en/tutorials/keras/*.ipynb` notebooks.

The 60 artifacts cover JSON model cards, Markdown experiment documentation,
and real notebooks. Every source URL, commit, byte size, SHA-256, and repository
license is recorded in `source_manifest.json`.

```bash
python3 benchmarks/real_artifacts/fetch_sources.py --fetch
python3 benchmarks/real_artifacts/fetch_sources.py
python3 benchmarks/real_artifacts/build_annotations.py
make study-replay
make study
make study-current-report
```

`fetch_sources.py --fetch` is the only networked step and is used only when
intentionally refreshing pinned sources. Without `--fetch`, it fails closed on
missing, extra, size-mismatched, or SHA-mismatched files. Likewise,
`build_annotations.py` checks the reviewed file by default; `--write` is an
explicit regeneration operation that must be reviewed before updating the
baseline.

The frozen copies make CI independent of GitHub availability. They remain
third-party files under their original Apache-2.0 licenses; see each vendored
repository `LICENSE` file. Benchmark annotations explicitly record whether
their labels are rule-derived, internally reviewed, or independently reviewed.
No internal label is described as external expert ground truth.

`make study-replay` checks the released v0.16.0 wheel against its published SHA-256
and compares its result with the historical v6 baseline. The wheel comes from the
[ReproCheck v0.16.0 release](https://github.com/nazkari86-lab/reprocheck/releases/tag/v0.16.0).
`make study` evaluates the current parser against the original criteria, so it
can exit with a failed research criterion. `make study-current-report` runs
the same evaluation for inspection and preserves the measured report even when
the target is unmet. The 40 original annotations cover the metric families
the study specified. Later parsers recognize additional types of reported
measurements that this corpus does not comprehensively label.

The deterministic v6 baseline excludes latency because it depends on hardware
and runtime load. It includes corpus hashes, repository commits, Wilson
intervals, paired-bootstrap results (5,000 samples, seed 2026), source-wise
summaries, two extraction baselines, and a 130-case mutation/control matrix.
`outputs/real-study-current.json` retains per-file latency and case records for local
inspection.
