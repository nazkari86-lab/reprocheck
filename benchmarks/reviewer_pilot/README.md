# Offline reviewer pilot

This kit tests whether ReproCheck helps people identify contradictions in small
ML evaluation projects. It is a separate pilot, with its own schema, cases and
analysis plan. The eight projects are **designed controls**. There are no
recorded human participants or results in this repository. The current human
sample is **N = 0**.

## Prespecified plan

Each reviewer inspects eight distinct projects once, four manually and four
with Studio. Each project includes the same types of inputs in both modes.
Each condition contains two clean and two defective projects. The two variants
in each of four matched pairs have different source data. Across each pair,
conditions are exchanged between adjacent allocation slots. Sixteen slots
balance condition and position for every case. Randomly allocate slots within
blocks of 16 before reviewing, using an independent coordinator. Do not choose
slots based on a participant's ability. For example, shuffle `range(16)` with
Python's `random.SystemRandom().shuffle` and add 16 for each subsequent block.
Record the allocation privately. The interface reveals the assigned mode, so
participants cannot be blinded to assistance. It hides the answer key and
control labels.

The primary endpoint is the participant-level proportion of correct
clean/defect decisions, with abstentions counted as incorrect. Report the mean
paired assisted-minus-manual difference. Secondary outcomes are the median
paired difference in total active seconds, false alarms (defect on a clean
case), misses (clean on a defective case), abstentions and their denominators.
The scorer also reports condition-level summaries. Time includes Studio use
and excludes explicit pauses. Confidence is collected on a 1–5 scale for
optional descriptive inspection.

Target at least 12 completed independent reviewers. Below 12, report descriptive
results only. Even at or above 12, this small pilot is descriptive and cannot
establish general effectiveness. Exclude incomplete, nonconsenting,
nonindependent or invalid records before unblinding, record exclusion counts
and reasons separately, and never impute missing values. The scorer rejects
invalid records and duplicates. Preserve original frozen files and hashes.
Do not revise the plan after viewing outcomes.

## Coordinator setup

Use Python 3.11 or later. The coordinator script uses only the standard
library. Run from the repository root and choose fresh output paths.

```sh
P=benchmarks/reviewer_pilot/pilot.py
python3 "$P" prepare /tmp/reviewer-pilot
python3 "$P" preview --key /tmp/reviewer-pilot/coordinator/key.json \
  --output /tmp/reviewer-preview
python3 "$P" score --key /tmp/reviewer-pilot/coordinator/key.json \
  --output /tmp/pilot-baseline.json
```

The preview is marked and cannot be scored. Open its `reviewer.html` locally
for a walkthrough. Keep the entire repository, script, coordinator directory
and key private from reviewers. The key contains answers and issued codes.
The checksum detects accidental changes and is not a digital signature.

Before recruiting or distributing, obtain the responsible institution's
approval and consent process as applicable. Arrange a private return channel,
confirm a supported browser and local Studio installation, and use anonymous
codes without names. Only after approval issue one packet per reviewer using
the preassigned slot and actual approval reference.

```sh
python3 "$P" issue --key /tmp/reviewer-pilot/coordinator/key.json \
  --code R001 --slot 0 --approval APPROVED_REFERENCE \
  --output /tmp/reviewer-R001
```

Replace the example code, slot and reference with the real values. Issue
sequentially from a single coordinator process. Duplicate codes and slots are
rejected. Send only the contents of that reviewer's output directory, including
`reviewer.html` and `cases/`. Never send the parent or coordinator folder.
The HTML works from disk. Each case includes actual CSV, report, metrics and
manifest files plus a ZIP for Studio. Reviewers need the entire directory and
a writable location for the downloaded response.

## Reviewer procedure

Open `reviewer.html`, choose English or Русский and read the consent text.
Start each timer before inspecting files. In manual mode inspect the files
without automated audit tools. In assisted mode open local Studio, upload the
provided ZIP and inspect the same files and Studio output. The page links to
`http://127.0.0.1:8000/studio?lang=en` or the Russian view. Start the local
ReproCheck server beforehand using the repository's documented web command.
Pause only for interruptions. Select a verdict and confidence while the timer
runs, then save the case. Use abstain when unable to decide. Do not discuss
cases or inspect other participants' responses. Download the JSON at the end
and return it privately. The page keeps responses in memory, so keep the tab
open until the download finishes. Timing and compliance are self-reported.

## Freeze and score

Archive the original response files and their SHA-256 hashes before scoring.
Record exclusions without inspecting the key. The coordinator can then run
```sh
python3 "$P" score --key /tmp/reviewer-pilot/coordinator/key.json \
  --output /tmp/pilot-results.json /private/responses/response-*.json
```
The output refuses overwrite and records response hashes. Scoring checks the
issued packet, consent, independence, case order, durations, confidence and
verdicts. It cannot establish that a person actually performed the review or
used the assigned tools. Keep the original responses and private key secure.

For a real-project extension, recruit independent reviewers with consent and
use permission-cleared, de-identified projects. Freeze the sampling frame,
case evidence, scope, independent reference adjudication, allocation and
analysis before review. Separate real-project results from these designed
controls. Consider timeouts, prior tool experience, order effects and
accessibility. Avoid sharing confidential projects with an external service.
The pilot does not measure scientific truth, publication acceptance or
performance on arbitrary research projects.

## Verification

```sh
PYTHONPATH=src:. python3 -B -m pytest -q -p no:cacheprovider tests/test_reviewer_pilot.py
```

Tests exercise actual project audits, archive contents, balance, blinded
packets, validation and scoring. Test responses are synthetic fixtures and
never count as human evidence.
