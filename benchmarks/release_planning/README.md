# Planning disclosure of two rankings

Engineering record for ReproCheck 0.46.0, including AI-assisted code and
experiments. This folder records how the software was tested. No live
leaderboard, private answer service or new human participants were used.

## Inputs and separation of stages

The [data source record](../double_release/README.md) identifies the
original [ChaosNLI annotations](https://aclanthology.org/2020.emnlp-main.734/)
and [Baan et al. prediction files](https://github.com/jsbaan/calibration-on-disagreement-data/tree/990e81cacadac5d0268160d1c02bad19d4ddb9a3).
The four splits contain 19,521 distinct rows,
3,083 reannotated items and 728 changed decisions under the greater-than-50
vote rule. Thirty MNLI annotations did not join. SNLI has two BERT and
three RoBERTa runs. MNLI has three RoBERTa runs. These are related seeds.
The four dev/test partitions came from original development data.
Human disagreement motivated the selected subset. Changes under this rule
do not establish ground truth. No new train/test split was drawn.

1. [Public inputs](tables.json) and [rules](protocol.json) at local
   commit `0ceee0d` precede the new risk and accuracy measurements.
   In each panel A counts hits on the whole split. B counts the disputed
   subset. Both unchanged hit vectors, the edited rows and their old
   labels and model responses are always known, even under silence.
2. The [planner](../../src/reprocheck/release_planner.py) receives only these
   public fields. It cannot accept a target order, vote histogram or the
   reference labels. [All policies and hashes](predictions.json) were
   fixed at `2eb1f29` before measuring realized guessing gains. The channel
   digests bind masses for every attainable full outcome under both priors.
3. [Scoring](score.py) checks the hashes, derives the released order
   and compares conditional guesses with the 100-vote rule. The full
   [measurements](observed.json) were saved at `f400654`. The
   [sensitivity calculation](sensitivity.json), second algorithm and
   public packet were added afterwards. The analyst had previously seen
   the original outcomes. Local commits provide an order of work, with
   no external registration, timestamp, blind human trial or fresh holdout.

## What the algorithm computes

Let a secret X choose one of the two non-old labels at each edited row.
A release Y reports the ordered top kA and kB, including boundary ties.
Depth 0 hides that table. The last two depth settings m−1 and m determine
the same complete order of m runs. Internally model j is encoded by its
number of strictly better competitors, capped at the requested depth.

The gain counts correctly guessed coordinates. The optimal expected
number of additional hits under a specified prior equals

    sum over outcomes y and rows i of max_b P(X_i=b, Y=y)
    minus sum over rows i of max_b P(X_i=b).

This applies the established [generalized gain framework](https://homepages.dcc.ufmg.br/~msalvim/publications/2012-CSF.pdf)
and [additive leakage](https://conferences.computer.org/sp/pdfs/csf/2014/4290a308.pdf),
scaled by item count relative to normalized accuracy. Marginal guesses
may form an infeasible joint key. An answer is logically forced for a
given release only when exactly one alternative has nonzero mass. Both
models give positive mass to every allowed key. We calculate the maximum
number forced over all attainable outputs and the total probability of
outputs forcing at least one answer. These quantities answer different
questions. A single worst output can have much smaller probability.

Under the uniform model both non-old alternatives have weight one.
Under votes, each weight is one plus its run count. Other predictions
abstain. The row factors are multiplied, so this computation assumes
independent edit choices under each model. The priors were chosen for
a stress test. Neither is a calibrated estimate of human decisions.
Changing prior, auxiliary information or the set of releases can change
the risk. The result supplies no guarantee of differential privacy.

The planner uses a finite generating function. Related exact counting
methods appear in [weighted voting power analysis](https://www.idescat.cat/sort/questiio/questiiopdf/25.1.4.bilbao.pdf).
[The Ladder](https://proceedings.mlr.press/v37/blum15.html) studies
adaptive submissions and leaderboard accuracy. Our implementation has
fixed predictions and asks about individual answers under two linked
rankings. No priority claim is made for the metric or counting technique.

- Reuse the mixed-radix score differences in the earlier counter. Orient
  each row so its encoded shift s is positive. Store whether alternatives
  were reversed. A zero shift leaves relative scores unchanged under both
  choices. These rows retain their prior and add zero to the expected gain.
- Form the sparse integer product of factors a + b z^s, using the oriented
  weights. Read both rankings from each terminal state. Positive masses
  avoid cancellations. With P = (a + b z^s) Q, recover the leave-one-out
  coefficients in ascending order by Q[t] = (P[t] − b Q[t−s]) / a.
  Each division must be exact. The right branch has mass b Q[t−s].
  Identical oriented factors share this calculation. Every factor reuses
  the original P. Only one quotient map is needed at a time.
- Sum joint masses by full outcome. Merge those outcomes for any pair
  of cutoffs. All decisions compare exact rational numbers. The browser
  performs these merges in BigInt from the hashed full-outcome cache.
  For small local files it enumerates the keys directly.
- The number of reachable differences may grow exponentially. The CLI
  caps input at 256 edits, 2–8 runs, three classes, one million states
  per layer, twelve million cumulative, 12,000 rank outcomes and two
  product checks of 36 million cells each. Exceeding a cap stops the
  exact calculation. The browser accepts 1–12 edited rows, 2–5 runs
  and at most 64,000 input bytes for custom examples.

## Decisions and observations

Default settings cap the expected additional hits at one under each prior
and allow no forced answer under any possible release. These are illustrative
settings. The planner maximizes the guaranteed number of pair relations,
counted separately in A and B. Showing k positions reveals at least
k(2m−k−1)/2 relations including ties. Some relations may already be
deducible. This is a coverage score. Equal utility is broken by lower
maximum expected gain, then larger A depth, then B depth.

| Split | Edits | Full outcomes | Mean extra, uniform | Mean extra, votes | Max forced | Default A / B | Mean cap alone A / B |
|---|---:|---:|---:|---:|---:|---|---|
| SNLI test | 178 | 472 | 4.095 | 0.264 | 66 | all / none | all / none |
| MNLI test | 210 | 23 | 2.019 | 0.324 | 6 | all / none | all / none |
| SNLI dev | 163 | 285 | 3.403 | 0.158 | 49 | winner / none | 3 / winner |
| MNLI dev | 177 | 23 | 3.642 | 0.565 | 54 | none / none | winner / none |

The table's mean gains and maxima concern full publication of both
rankings. SNLI test illustrates scale. Under votes an outcome forcing
at least one answer has probability about 6.52 × 10⁻¹¹. A specific
witness forcing 66 has probability about 4.18 × 10⁻²⁹. Neither is a
measured frequency. Under both actual full rankings no individual
answer was forced on any of the four splits.

| Split | Vote baseline hits | Both full | Difference | Tie range | Reduction in mean Brier loss |
|---|---:|---:|---:|---:|---:|
| SNLI test | 149 | 150 | +1 | 0 to +2 | 0.001351 |
| MNLI test | 150 | 151 | +1 | −1 to +3 | 0.002876 |
| SNLI dev | 136.5 | 136.5 | 0 | 0 to 0 | 0.001921 |
| MNLI dev | 126 | 128 | +2 | +1 to +3 | 0.006267 |

Half credit for ties was fixed in advance. The recorded criterion of
positive differences on both test splits is met by one hit each.
On SNLI test two ties became correct, one former error was corrected
and one correct guess became an error. On MNLI test three ties became
correct and one became wrong. In both tests all net gain came from
breaking ties. The post hoc tie ranges let each item use either
deterministic choice at a tie and reuse that choice if the item ties
again. Extremes use hindsight. These are sensitivity bounds, with no
confidence interpretation. The data do not establish stable improvement.

The default plan for MNLI test had an expected gain of about 0.902 under
uniform and 0.128 under votes. Actual gain was +2. On SNLI test that plan
had zero realized hit gain and increased mean Brier loss by about 0.000181.
That difference matters when interpreting an average cap. The planner
never uses the realized results in choosing how much to publish.

## Verification

- Python exhausts every key for 64 seeded small tables, all schedules
  and both priors. It compares every event mass, item marginal, forced
  count, witness and gain, including identical views, ties and invalid
  predictions. The baseline mode also tests 256 inert rows and exact
  budget comparisons. The existing `order-overlap` command handles one
  observed pair separately.
- An independent GPT-6.1-sol reviewer reconstructed the expected-risk
  computation on MNLI using a leave-one-item-out dynamic program. All 36
  schedule/prior records, including exact gain and forced probabilities,
  matched along with both types of recommendation. Its exhaustive control
  covered 216 case/schedule/prior combinations and 2,610 output groups.
  A separate GPT-6.1-sol review located antecedents. Neither is expert
  validation of the mathematical assumptions, annotation quality or cryptography.
- [backward.py](backward.py) uses a different score origin, base, integer
  forward and reverse sums and no imports from the main code. It checks
  all 24 vote-based posterior vector hashes, including repeated schedules,
  and the four maximum-forcing witnesses. It confirms existence of those
  examples. The upper bound still depends on counting all possible outcomes.
- [packet.py](packet.py) materializes the chosen releases from previously
  generated proof files. The reader recomputes allowable depths from the
  public inputs, requires the exact file set, rebuilds panels, and checks
  the native proofs at those depths using the pinned enrollments. When
  both are included, the native linked verifier checks that they share
  commitments. In this run every approved nonempty publication uses A alone.
  The compact packet contains three proofs, three anchors, the public
  input and contract. The checker rejects an extra ranking, an altered
  public table, a wrong pin and a separately valid proof for the wrong depth.
  The scope is canonical contents inside this directory. It cannot detect
  other releases elsewhere, hidden channels, dishonest source data or a
  breached enrollment. The full research package also includes earlier
  releases. Use the selected packet alone for the file-set check.

## Reproduction from the source directory

Install the packaged wheel or the local project. No optional ML packages
are needed for these measurements. In a shell with Python 3.11+ run

```sh
K=benchmarks/release_planning
D=$(mktemp -d)
reprocheck order-plan --tables examples/release.json
python -B "$K/forecast.py" "$D/channels"
python -B -S "$K/backward.py"
python -B -S benchmarks/double_release/fetch.py "$D/raw"
python -B benchmarks/double_release/rebuild.py "$D/raw" "$D/reference.json"
python -B "$K/score.py" "$D/channels" "$D/reference.json"
```

Only the download step needs the upstream data host. The first five commands
through the backward check work offline after installation. For the packet
run the following with a Rust toolchain, crate dependencies, the trusted
contract digest and the extracted disclosure directory. Never treat an
untrusted receipt as a source for its own expected pin.

```sh
export CARGO_TARGET_DIR="$D/target"
cargo build --locked --release --manifest-path benchmarks/sealed_rank/Cargo.toml
app="$D/target/release/reprocheck-rank"
python -B "$K/packet.py" --app "$app" --pin "$EXPECTED_PIN" --folder ../selected
python -B "$K/packet.py" --app "$app" --from-proofs ../two-orders --folder "$D/new" --controls ../two-orders
```

This retrospective demonstration includes its own digest for replication.
A real organizer would need to authenticate the public inputs, policy and
commitments independently before issuing the reports. This release was
not registered or authenticated by an external organizer.
