# What can still be checked when image IDs are missing?

This folder packages the evidence used in the bilingual defense. ReproCheck 0.60.0
checks file consistency, numerical conventions and conditional comparisons. These
outcomes have different units. Never combine them into an overall accuracy.

## Replay

Install the package from the repository root. This first command uses the archived
integer endpoints and original tsml-eval files. No network, model weights or GPU.

```sh
python -B benchmarks/infomatrix_2027/replay.py
```

For a full reconstruction, use the [pinned linkage environment and commands](../linkage/README.md#reproduction-and-checks)
including the source acquisition, reference solver, C++ cross-check, summary,
recovery and CLI verifier. Then run the following from the project root.

```sh
python -B benchmarks/infomatrix_2027/replay.py --raw inputs/base
python -B -I -S benchmarks/reassessment/standalone.py --raw inputs/base --csv panel.csv
reprocheck class-audit --rows panel.csv --classes 1000
```

Default mode compares exact CSV bytes. Only use `--write` in a scratch checkout
when deliberately regenerating the four derived tables. The application serves
a [cached report](../../src/reprocheck/static/imagenet.json), labelled as such.
The raw panels and images are not redistributed.

## Data dictionary and chronology

* [numbering.csv](numbering.csv) contains 102 one-based column numbers per source.
  Hits compare literal labels on 50,000 rows. Rank is one plus the number strictly
  better. The [source comparison](../codebook/README.md) follows the original
  anomaly. This is a retrospective example, with no causal or intent inference.
* [pairs.csv](pairs.csv) contains all 5,151 unordered ModelSelector pairs. A
  and B are columns, in the order in the file. All four endpoints are A minus B
  in hits on 46,837 scored images. The [local protocol](../linkage/protocol.json)
  predates these bounds but nominal outcomes were known. Shared extrema give
  1,622 strict decisions, 3,519 two-direction cases and ten fixed ties. Separate
  bounds give 774 strict decisions. The pairs share columns. The intervals
  bound identification uncertainty, not sampling uncertainty.
* [controls.csv](controls.csv) runs the [local test plan](protocol.json) on all
  13 classification runs selected by the [existing source manifest](../external_tsml_eval/protocol.json).
  The reference copy, ordinal IDs, single training row and six versions of each
  run are constructed. Arithmetic means agreement with a freshly transcribed
  count for the submitted rows. It agrees on 78/78 by design. All 26 aligned
  variants link, 39 known faults conflict and 13 keyless variants require review.
  None of the 13 preselected truth swaps left accuracy unchanged.
* [swaps.csv](swaps.csv) answers a separate exploratory question. For every
  unordered pair of rows with different true classes, exchange the two truths,
  leaving both predictions in place. For cells (a,p) and (b,q) of the confusion
  table the hit change is [a=q]+[b=p]−[a=p]−[b=q]. Multiply by the cell counts'
  product. This counts 1,911,025 exchanges analytically. In 141,138 the change
  is zero. This is an exhaustive sensitivity calculation, not a count of corrupt
  originals or completed audits. Different files share datasets and algorithms.

The [reviewer pilot](../reviewer_pilot/README.md) contains no participant results.
See [sources and limitations](../linkage/README.md) for the failed recovery target,
the six filename controls, and the two independent implementations.

## Regression record for 0.60.0

The original sklearn Iris and diabetes prediction files have no sample IDs.
An alignment claim cannot be verified on either. Both now require review even
when their arithmetic is correct. On the unchanged real-corruptions protocol,
all eight seeded faults were still detected. The number of clean controls
without any finding fell from 3/3 to **1/3**. The two new warnings are real
coverage limits and have been kept in the current result.

The full gate checks the original v1 experiment twice. The archived 0.16.0
wheel has to reproduce all 0.15.0 case outcomes and totals exactly. For the
current build the checker additionally requires precisely one inconclusive
linkage finding on every unkeyed Iris and diabetes case. All other findings
and the original data, runner, design lock and frozen results are preserved.
The external audit checks require the missing-key issue, correct arithmetic,
and a valid certificate in both cases. The 78-case extension tests inputs
where ID linkage can actually be assessed.

Only the optional ML dependency set changed in the follow-up maintenance
commit. Historical registrations retain their original environment and
hashes. Do not install requirements from archived third-party test inputs.
