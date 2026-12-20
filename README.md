# ReproCheck

[![CI](https://github.com/nazkari86-lab/reprocheck/actions/workflows/ci.yml/badge.svg)](https://github.com/nazkari86-lab/reprocheck/actions/workflows/ci.yml)

**Can the files support the claim?** ReproCheck traces a result back to a report
line, predictions and test data. It flags conflicting labels, repeated examples
and inconsistent metrics. If a file has lost its item identifiers, the research
lab can bound a paired comparison under explicit matching assumptions.

[English and Russian defense materials](docs/infomatrix/) ·
[Reproduction guide and CSVs](benchmarks/infomatrix_2027/) ·
[All studies and commands](RESEARCH.md) · [License](LICENSE)

## New in 0.61.0

**How many mismatched classes would change the decision?** Studio now
computes the smallest number of blocks that could remove a guaranteed lead.
It identifies one such set and lets a reviewer verify a saved certificate
against the original CSV without running the optimizer again.

[Open the paper](docs/infomatrix/Paper/ReproCheck-EN.pdf) /
[Читать по-русски](docs/infomatrix/Paper/ReproCheck-RU.pdf) /
[Explore the methods and results](benchmarks/pairing_stress/)

[Download the interactive comparison matrix](https://github.com/nazkari86-lab/reprocheck/raw/refs/heads/main/docs/infomatrix/Explore.html)
and open it offline in a browser. Compare any of 5,151 pairs, change the
number of unpaired classes, or export the interval at every value of k.
Try columns 1 and 6 at 115 classes, then click **k = 116**.

![Studio showing 1,515 decisions at ten potentially unpaired classes](docs/infomatrix/Studio.jpg)

## Try it on your computer

Python 3.11–3.14. Start from a checkout. The commands below are for macOS/Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
reprocheck serve
```

Open [Studio in English](http://127.0.0.1:8000/studio?lang=en) or
[Студию на русском](http://127.0.0.1:8000/studio?lang=ru). The server binds to
loopback by default. Keep it local. The browser sends files to the server.

1. **Open a worked example.** The report says 25%. Three of four predictions
   are correct. Correct both reported numbers and run again. One test item
   still occurs in training. A corrected line cannot repair the split.
2. **Try conflicting test labels.** The prediction file supports 75% internally.
   Two test labels disagree by ID. The underlying evidence cannot verify the claim.
3. **Try the research lab.** Inspect the cached public ImageNet case or upload
   [three paired rows](examples/shared-three.csv). The two possible assignments
   give the same winner. [These four rows](examples/undecided.csv) allow both.
4. **Use your files.** Supply a report and CSVs or a ZIP with a single
   `reprocheck.json` project. The [classroom view](http://127.0.0.1:8000/course)
   checks up to 20 audit JSONs at once and exports CSV. Integrity does not
   authenticate authors or prove that the original inputs were correct.

## Test a broken pairing in one minute

With Studio running, open the [interactive curve](http://127.0.0.1:8000/studio?lang=en#pairing)
or [график на русском](http://127.0.0.1:8000/studio?lang=ru#pairing). Move the
slider to change how many classes could have lost the pairing. The chart
uses archived data. Use the linkage form below it to calculate on your own file.

```sh
reprocheck link-stress --rows examples/shared-three.csv
```

The first row guarantees a one-hit advantage for A if the other two rows
remain paired. With one block unpaired, the smallest gap falls to −1 and
the largest rises to +3. Check the IDs of the second block before publishing
a winner. The result names one possible explanation, not an observed error.

## Input contract

For classification use `id,y_true,y_pred` in predictions and `id,label` in the
test split. Order may differ. Provide both training and test files to check
split overlap and cross-file alignment. Shared `id` and `item_id` fields take
precedence over explicitly selected identity columns for prediction linkage.
Set the positive label for binary F1, or report the averaging rule explicitly.

The report distinguishes exact recomputation, values supplied in a metrics
file, absent evidence and conflicts. A project status of `passed` covers only
the checks performed. The tool cannot certify all claims in arbitrary prose,
prove data provenance, detect every leak or recreate a training run.

## A reproducible result

On a fixed public panel of 102 prediction columns, withholding links to revised
labels within each original class leaves 5,151 comparisons. Using the same
matching for both models establishes **1,622 strict orders**. Subtracting
separate ranges establishes **774**. A further 3,519 allow either winner
and ten are fixed ties. These are conditional decisions on dependent pairs.

Allow arbitrary loss of pairing in up to ten of the 1,000 classes and **1,515**
pairs still have a guaranteed winner. This retains **741 of 848** additional
decisions. [Check every threshold](benchmarks/pairing_stress/thresholds.csv)
or [rebuild the full analysis](benchmarks/pairing_stress/).

```sh
python -B benchmarks/infomatrix_2027/replay.py
python -B benchmarks/pairing_stress/replay.py
reprocheck link-bounds --rows examples/shared-three.csv --proof joint.json
reprocheck link-verify --rows examples/shared-three.csv --proof joint.json
```

[Full method, input hashes and counterexamples](benchmarks/linkage/) ·
[Label conventions](benchmarks/codebook/) · [Designed reviewer pilot, human N = 0](benchmarks/reviewer_pilot/).
The [historical studies](RESEARCH.md) include failed hypotheses and version-specific results.
The [v15 holdout](benchmarks/cross_project_holdout_v15/) recovered 145 of 220
annotated claims with its frozen extractor. Inspect extraction before trusting a report.

## Automation and development

Use `reprocheck check --help` for project manifests or the [GitHub Action](action.yml).
Pin the reviewed commit when using it in another repository. Never publish
private student files or unredacted certificates as public CI artifacts.

```sh
python -m pip install -e '.[dev]'
make lint
python -m pyright src tests
python -m pytest --cov=src/reprocheck --cov-fail-under=97
```

[Architecture](docs/ARCHITECTURE.md) · [Citation](CITATION.cff) ·
[Contribution and AI disclosure](docs/infomatrix/README.md)
