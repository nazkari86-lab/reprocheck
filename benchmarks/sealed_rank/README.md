# Checking a leaderboard against a pinned set of corrections

**Engineering record, ReproCheck 0.44.0.** The reader sees old keys, item IDs,
model answers, scores on unchanged items, a ranked prefix and cryptographic
evidence. The reader need not receive the corrected classes or a selection
of candidate replacements. A separate integer calculation asks how much
the public order itself constrains possible answers.

This is a research prototype. The data were already public and the authors
had already seen the rankings. No real private evaluation was run. No
external party authenticated the enrollment, evaluated answer quality or
audited this protocol. Keep sensitive information out of the demo.

## What changed relative to the previous experiment

The [older reader](../key_sets/README.md) proves the same ranking for all
alternatives listed by a publisher. It trusts membership of the reference in
the list. Those lists can help predict the selected answers. Here the
organizer commits to a single vector and proves its ranking. The statement
is about that committed vector. The hypothetical centers used below play
no role in verifying a cryptographic proof.

The [local design](protocol.json) at 5156137 followed the six-panel study
and an independent computational check that every single non-old answer
remained possible given the top five. The [radius extension](radius.plan.json)
at 2c23b86 followed inspection of per-comparison upper bounds. Both precede
the measured centers and proof sizes. [Centers and vote choices](centers.json)
were saved at d3e11ad before comparison against the reference. These local
commits do not establish an external timestamp. The public data, annotation
rules, limitations and licenses are described in the [six-panel
record](../key_sets/README.md). Four panels share CIFAR examples, MNIST
uses twenty settings of one method, and Redux uses historical HELM runs.
A separate native GPT reviewer constructed 52 keys for the individual
support check. Recomputing all scores with integers confirmed that these
cover all 1,605 single assignments. This is a computational cross-check
with no human adjudication.

## What the verifier actually checks

1. A reader must already trust the public panel and the expected SHA-256
   digest of the enrollment document. The panel is bound byte for byte.
   Its edited rows contain an ID, the old class and a vector of responses.
   An invalid response of -1 always misses. Input limits are 2–128 models,
   2–32 classes, 1–256 edited items, at most 1,024 allowed class positions,
   and unchanged hit totals between 0 and 10^9. Each old key is excluded.
   The full research package includes references for replay. The one-panel
   review package is designed to contain public material only.
2. For a row with C classes there are C−1 eligible categories. For each
   indicator x, use a Ristretto Pedersen commitment xG + rH. Choose C−2
   random masks and use the negative of their sum for the last. Send only
   the first C−2 points. The verifier derives the last as G minus their
   sum. An aggregate 8-bit range proof covers **all** indicators, including
   derived ones. Subject to binding and soundness, the indicators in a row
   are nonnegative integers summing to one. Even 31 times 255 is far below
   the group order. Precisely one eligible class therefore scores a hit.
3. The verifier computes each model's score commitment by adding its
   unchanged total times G and the appropriate row points. Predictions of
   the old key and invalid responses contribute zero. No per-model hit total
   for the edited rows is transmitted.
4. Every adjacent pair of tier representatives needs a strict advantage.
   Each other member of a tie must match its representative in both
   directions. The last tier must strictly outrank every outsider. A valid
   prefix stops on the first tier reaching k. These constraints include ties
   crossing the cutoff. A directed condition has slack equal to the left
   score minus the right score minus t, with t=1 for strict and 0 for weak.
   The target point for each condition is computed by the verifier, never
   supplied separately by the issuer.
5. Prove that the selected slacks lie in a nonnegative range. Even the
   largest possible signed gap here is below 2^31 in magnitude. A negative
   slack represented modulo the group order cannot be in the accepted
   32-bit range. Powers of two are padded with public commitments to zero.
   The two Merlin transcripts have different domain separators. Membership
   binds the panel digest. The ordering transcript binds the enrollment
   digest, k, method and ordered groups. The verifier checks these against
   the requested cutoff and pin. For an order guaranteed by the panel alone,
   the pruned report must have an empty ordering proof. Enrollment validation
   is still required. A proof is not a signature.
6. The native tool uses OS randomness. The WebAssembly reader uses the
   browser's Web Crypto randomness for randomized verification. The holder
   module is excluded from the browser build. The reader takes a fresh
   instance for each request and the page does not send network requests.
   The closed file contains masks **and** labels. Keep it separate. Use an
   access-controlled private directory and new paths. The local tool does
   not encrypt storage, guarantee erasure or provide side-channel protection.

The protocol uses [Bulletproofs](https://web.stanford.edu/~buenz/pubs/bulletproofs.pdf)
through the [Rust aggregate range API](https://docs.rs/bulletproofs/5.0.0/bulletproofs/struct.RangeProof.html).
The application logic and composition have not had an independent security
review. The crate configuration selects the serial backend explicitly.
Build from this directory to apply it. See the [backend advisory](https://rustsec.org/advisories/RUSTSEC-2026-0620).
Do not treat a successful local check as proof of provenance, collection
time, truthful grading, protection against selective publication or general
confidentiality.

## Which comparisons need a proof?

The direct baseline uses all the comparisons above at 32 bits. For each
comparison the pruned verifier adds the worst contributions per row
over all non-old classes. A nonnegative sum including the fixed part implies
the condition publicly. For remaining slacks f and g, the same row operation
on f−g decides whether f is everywhere at least g. In that case g≥0 already
implies f≥0. Keep the minimal functions under this partial order and the
first representative of each equivalence class. Transitivity justifies
dropping the others. Choose an aggregate width of 8 or 16 using public
maxima. A live slack varies by at most twice the number of edited rows
and has a negative minimum.

[Observed results](results.json) cover all 18 orders and two proof modes.
Both modes use one common enrollment per panel. The k=5 rows follow.
Last two columns count binary proof bytes before hexadecimal serialization.
The anchor column counts the whole JSON enrollment including membership.

| Panel | Edits | Exact d | Anchor bytes | Claims | Live | Direct bytes | Pruned bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| human-4070 | 54 | 10 | 29900 | 79 | 2 | 1056 | 544 |
| human-5592 | 54 | 54 | 29900 | 79 | 0 | 1056 | 0 |
| cleanlab-4070 | 18 | 6 | 11340 | 79 | 1 | 1056 | 480 |
| cleanlab-5592 | 18 | 18 | 11340 | 79 | 0 | 1056 | 0 |
| mnist | 10 | 10 | 7116 | 19 | 0 | 928 | 0 |
| redux | 73 | 3 | 11468 | 41 | 3 | 992 | 608 |

At k=5, 370 of 376 tests follow from public row bounds. Dominance removes
**zero** further tests at any measured cutoff. A duplicate-column unit
test exercises the dominance rule. The public maxima permit 8 bits on all
live examples. These experiments compare a combined reduction against a
direct baseline, so they cannot attribute every saved byte to one change.

| k | Direct claims | Live | Direct proof bytes | Pruned proof bytes | Direct total | Pruned total |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 376 | 2 | 6144 | 544 | 153769 | 142569 |
| 5 | 376 | 6 | 6144 | 1632 | 153885 | 144861 |
| 10 | 377 | 17 | 6144 | 2976 | 154035 | 147699 |

Each total counts all six panels (39,488 bytes), six anchors (101,064)
and the corresponding six JSON reports once. It excludes the program,
trusted pin transport and the separate extension experiment. The k=5
decrease is 73.44% of binary order-proof bytes and 5.86% of total bytes.
For comparison the older linked alternatives occupy only 8,677 bytes
plus the same panels. They make a different statement and assume membership.

The first local release run on Apple Silicon with rustc 1.95.0 had median
elapsed times across the six k=5 cases of 292 ms for enrollment, 465 and
14 ms for direct and pruned issuance, and 145 and 55 ms for verification.
These are single process-level observations per case, including startup.
Direct ran first. No speed or statistical generalization follows. See
timings.json in the packaged sealed-example folder.

## Exact limits on what the order alone rules out

Ignore the commitments for this separate logical calculation. Define d as
the largest integer for which **every** assignment of legal values to
**any** d coordinates can be completed to some key yielding the public
prefix. Different assignments can have different completions. This asks
about the projection of a set of keys, independently of any particular
reference. A d of 10 does not mean the true ranking tolerates arbitrary
changes to ten of its labels.

For a candidate center with the required order, take any required comparison.
Changing one row can cost up to its current contribution minus its minimum
over permitted classes. Sort these nonnegative losses. The sum of the d
largest is exactly the greatest loss attainable by changing at most d rows.
If every comparison survives, every assignment to any d rows extends by
keeping the center elsewhere. This lower certificate uses a single Hamming
ball. In general the projection property can hold even without such a ball.

[Center search](support.py) starts from the slack L at all row minima for
each comparison. With gains g_i above those minima, the slack after the
d worst losses is

```text
L + max over h in {0,1,2} of (sum_i min(g_i,h) - d*h).
```

For each h the expression is bounded by the sum of the gains left after
removing the largest d. Choosing a threshold at the d-th gain attains it,
with h=2 for d=0. Each gain is 0, 1 or 2. The implementation enumerates
thresholds for the few live claims and uses SciPy for feasibility. Only
three live claims occur at most for these top-five cases. This approach
can scale poorly when many comparisons are uncertain.

For the upper certificate, maximize a required slack. Force the rows with
the largest contribution ranges to take their least favorable classes.
Once the best remaining slack is negative, that partial assignment cannot
extend. If its size is d+1 and the lower certificate gives d, the bounds
meet. A radius equal to all rows needs no obstruction. All six intervals
close. [Replay](replay.py) checks 1,820 ordered directions with integer
arithmetic using all relevant pairs, independently of the short edge list.
This proves coverage of all 1,605 single and 283,905 two-row assignments
by counting projections. There were no 283,905 independent experimental
trials. The Python CLI recomputes bounds from any candidate center and
reports gaps. See the two-question example in the main README.

## Guessing residual answers

The [control](vote_control.py) compares three rules. The first maximizes
per-row model votes over non-old classes. The second maximizes total votes
given only the same public top five. The third uses the earlier linked
domains. The actual proof bytes play no role in this comparison. For local
ties the smallest class or lexicographically first stored vector wins.
If independent votes violate the ranking, the constrained rule uses the
frozen solver witness. The brackets below show the actual range of matches
over **all** tied optima. The reference is used for scoring the choices.

| Panel | Panel only | With order | All optimal with order | With linked choices | All optimal linked |
|---|---:|---:|---|---:|---|
| human-4070 | 33 | 32 | 32–32 | 49 | 49–51 |
| human-5592 | 33 | 33 | 33–35 | 48 | 48–52 |
| cleanlab-4070 | 11 | 11 | 11–11 | 17 | 17–17 |
| cleanlab-5592 | 12 | 12 | 12–12 | 17 | 17–17 |
| mnist | 8 | 8 | 8–8 | 8 | 8–9 |
| redux | 60 | 61 | 61–62 | 67 | 66–69 |

The previous uniform tie rule gave expected linked hits of 50, 50, 17,
17, 8.5 and 67.5 in that order. A change in tie handling alone can change
the displayed hits. MNIST has overlapping ranges. On Redux the public order
can also improve a guess over independent plurality.

For the two constrained optima add a nonnegative multiple of a required
slack to the vote objective. Its maximum over independent rows is an
upper bound for feasible keys. Multipliers 8 for columns 75 versus 74 on
human-4070 and 5 for 31 versus 41 on Redux, indexed from zero, give
bounds 1,623 and 1,958 attained by the stored choices. These prices came
from the LP relaxation. The remaining cases attain the unrestricted bound.
Enumerate tied best adjusted choices per row by dynamic programming on
the still uncertain margins. Keep only feasible states with zero slack
on positively priced constraints. Those conditions are necessary and
sufficient for equality in the bound. Record minimum and maximum matches
and counts in [the vote record](votes.json). The range calculation was
added after freezing the choices.

## Prior work and scope

Relevant work includes [verifiable model evaluations](https://arxiv.org/abs/2402.02675),
[TRUCE](https://arxiv.org/abs/2403.00393) and [attestable audits](https://arxiv.org/abs/2506.23706).
The largest-loss bound relates to [budgeted uncertainty](https://pubsonline.informs.org/doi/10.1287/opre.1030.0065)
and the projection requirement to [covering arrays](https://arxiv.org/abs/1901.03594).
The application here studies corrected categorical keys, checks tie-aware
ordered prefixes, and supplies exact extension witnesses and obstructions.
No priority claim is implied.

## Reproduction

Run the following from the copy of this directory in the full package.
Use stable Rust, Python 3.12, NumPy 2.5.2 and SciPy 1.18.0. Install the
Python wheel as described in README-RU.md. The Rust binary is separate.
Use a fresh secure working directory. Rust dependencies are locked.
The first build may need registry access.

```sh
D=$(mktemp -d)
export CARGO_TARGET_DIR="$D/build"
cargo build --release --locked
cargo test --release --locked
app="$D/build/release/reprocheck-rank"
cli=$(command -v reprocheck)
p=../../../sealed-example
x="$p/human-4070"
"$app" verify "$x/panel.json" "$x/anchor.json" aa923165c3f22ca089c63dcdc090df4c795b5862a39f5adc74ce557fae971da2 5 "$x/pruned-5.json"
"$cli" order-radius --panel "$x/panel.json" --witness "$x/center.json" --top 5
python3 -B support.py
python3 -B -S vote_control.py --folder ../../../keys-example
python3 -B -S replay.py --app "$app" --cli "$cli" --folder "$p" --linked ../../../keys-example
python3 -B -S experiment.py --app "$app" --out "$D/fresh"
python3 -B -S replay.py --app "$app" --cli "$cli" --folder "$D/fresh" --linked ../../../keys-example
```

All fresh enrollments should have different pins. The full public results
table deliberately excludes randomness and timings. A different optimizer
may return different centers. The archived witnesses can be checked without
SciPy. The companion browser verifier can be rebuilt with

```sh
rustup target add wasm32-unknown-unknown
cargo build --release --locked --lib --target wasm32-unknown-unknown
cmp "$D/build/wasm32-unknown-unknown/release/reprocheck_rank.wasm" "$p/reprocheck_rank.wasm"
```

For a new example prepare a panel in the earlier format and a reference
object with one labels array in row order. Require a different class from
the old one on every edited row. The enrollment prints the expected pin.
Transfer it independently, before receiving the ranking report. Never send
the opening file or reference to the reader.

```sh
"$app" enroll panel.json reference.json anchor.json "$D/opening"
"$app" issue panel.json anchor.json "$D/opening" 5 pruned report.json
"$app" verify panel.json anchor.json "$EXPECTED_PIN" 5 report.json
```

The browser uses the same verification library as the native checker.
Agreement tests packaging and runtime behavior. They do not constitute
two independent cryptographic implementations.
