# Verifying both decisions on a closed test

Technical record for ReproCheck 0.50.0. This is a local engineering replay
using previously seen, public data from the [OpenML study](../conditional_gap/README.md).
The bundled proofs use new masks. The proof archive contains the model
predictions and no private opening files. The companion explorer deliberately
shows known archive gaps to explain the rule. It is not a live hidden test.

## What can be checked

For the frozen default policy the judge can certify an absolute difference
of at least two correct answers, or make no claim. The reader checks that
the decision matches the enrolled disagreement labels. A complete roster
also lets the reader reject an omitted decision. Authentication requires
a trusted verifier and a separately obtained digest for the exact roster
or individual enrollment. A page containing both the data and the expected
hash demonstrates internal consistency. Anyone free to replace the hash
can construct another valid experiment.

The verifier assumes that the public panel, row order and slot have been
specified in advance. It does not verify model execution, dataset identity,
label quality, who enrolled, when they enrolled, prior selection, refusal
to deliver the whole archive, or additional releases elsewhere. Agreement
positions cancel and their labels are outside the enrollment. No raw
OpenML row IDs enter the proof. The research replay separately reconstructs
the row order and checks the public panel against the OpenML inputs.

## How to verify the bundled public data

Run from the repository root, or from `source` in the distribution.
Build within the crate directory to load the existing serial backend
configuration. The first Cargo build may need to download locked crates.
Python 3.11 or newer suffices for the public roster reader.

```sh
(cd benchmarks/sealed_rank && cargo test --locked --release && cargo build --locked --release)
B=benchmarks/sealed_rank/target/release/reprocheck-rank
F=benchmarks/pinned_gap
ROOT=df710b8eefae91dc95538e0cd5aa2fe151d412db66d8aada522a3bb086ad001c
python3 -B "$F/roster.py" "$B" "$F/packets.json" "$ROOT"
python3 -I -S -B benchmarks/conditional_gap/verify.py
```

The reader reconstructs the exact bytes of [roster.txt](roster.txt).
Each line is an ASCII slot, a space, the lowercase SHA-256 of an enrollment,
and one LF. Slots must be unique and strictly increasing. Every enrollment
and every proof must pass. The second command independently rechecks all
99 numerical policy optima from the earlier study, including defaults.
An additional archive checker uses separate group and hash implementations,
with no invocation of Rust or WebAssembly. It requires Node.js on a
little-endian host and the two dependencies in the shipped npm lock.
Tested on Node 26.5.1. Run it from a working copy.

```sh
npm ci --prefix "$F/oracle" --ignore-scripts --no-fund --no-audit
node "$F/oracle/check.mjs" benchmarks "$ROOT"
```

The JavaScript checker targets the fixed archive, rebuilding membership,
signed aggregates and challenges using @noble/curves and @noble/hashes.
It derives the allowed hit counts from the pinned 0.49 numerical study.
It also flips one bit of a scalar response in every outcome proof while
keeping the byte length unchanged. This additional implementation shares
the design and research team. It is not an external audit.

## Make a fresh demonstration with public examples

Use a new local directory. The private output contains the disagreement
answers and their masks in plaintext. It must never be shared. The
example below simulates the holder and reader on one host. In an actual
evaluation, secure and publish the enrollment digest independently before
issuance. Use one preselected policy and one disclosure per test.

```sh
W=$(mktemp -d)
P=examples/gap.json
PIN=$("$B" gap-enroll "$P" examples/gap-key.json example "$W/anchor" "$W/private")
printf '%s\n' "$PIN"
"$B" gap-issue "$P" "$W/anchor" "$PIN" "$W/private" "$W/report"
"$B" gap-verify "$P" "$W/anchor" "$PIN" "$W/report"
python3 -B "$F/export.py" "$B" "$P" "$W/anchor" "$PIN" "$W/report" "$W/packet.json"
```

Upload only `packet.json` to the offline gap reader's file check and enter
the independently saved PIN. The transport is a JSON array of four strings
containing the exact public panel, the enrollment, its digest and the
outcome document. The external pin must match the carried digest. The
exporter verifies all three documents before writing to a new file.
The Python `order-gap` command and the explorer's custom prediction form
still produce the small feasibility-only receipt. Those files cannot serve
as proofs against a pin. The native holder is excluded from WebAssembly.
The Rust reader requires two different model names without control characters,
1–20,000 binary prediction pairs, at most 32 disagreement rows, and a short
public slot identifier. Give slots public opaque names independent of answers.

## Proof format and derivation

* Use the [Ristretto Pedersen generators](https://docs.rs/bulletproofs/5.0.0/bulletproofs/struct.PedersenGens.html)
  from the existing [rank verifier](../sealed_rank/README.md). For each
  disagreement at original position i, enroll one compressed point
  Cᵢ = yᵢG + rᵢH. The binary proof shows knowledge of an opening for 0 or 1.
  The prover samples masks and proof randomness independently using OsRng.
  The verifier checks canonical point and scalar encodings, lengths, unique
  cells, version, panel hash and the policy mask. Mask bit g encodes whether
  gap g is certified. The binary transcript binds the full ordered commitment
  vector, the row number, schema, panel hash, mask and slot.
* Add Cᵢ for first-model prediction 1 and G − Cᵢ for prediction 0. The sum
  is tG + RH where t is the first model's hits on d disagreements. The
  second model gets d − t. The score difference is 2t − d. This calculation
  also gives a signed sum of masks. All relevant counts are at most 32,
  far below the group order. With d = 0 the sum is the identity and only
  the no-claim statement is possible.
* The reader derives the ordered set of t in 0 through d for which
  membership of |2t − d| in the mask equals the transmitted Boolean.
  For d = 4 the mask contains only 2. A positive proof therefore covers
  t in {1, 3}. A negative proof covers {0, 2, 4}, including large wins.
  The verifier rejects an empty witness set. Neither direction nor the
  exact hit count appears as an extra field.
* Both checks use the classical [OR construction](https://ir.cwi.nl/pub/5182).
  For commitment P each branch j asks for an opening of P − jG to the
  blinding base. The verifier reconstructs Tⱼ = zⱼH − cⱼ(P − jG). It
  checks that the sum of cⱼ equals the [Merlin transcript](https://merlin.cool/transcript/ops.html)
  challenge reduced from 64 bytes. The branch list, P and every Tⱼ are
  included before the challenge. The real branch uses a fresh nonce k,
  its challenge share is the remaining challenge and z = k + cr.
  Simulated shares use independent challenges and responses. The outcome
  domain is distinct and binds the schema, enrollment digest and Boolean.
  Proof data are 64 bytes per possible branch, including two per binary
  cell. Length depends on the public rule, disagreement count and output.

The [conditional odds calculation](../conditional_gap/README.md) concerns
one bit under independent priors from 1/3 through 2/3, with up to one
other exact answer known. The factor 5/4 is **not** a proven unconditional
bound on the complete file. Additional hiding and binding rely on discrete
logarithm hardness, the Fiat–Shamir model, the implementation, and honest
fresh randomness. This project provides no formal composition proof, timing
or storage protection, secure erasure, or defense against covert signaling
by the issuer. Never use the prototype for real sensitive answers.

## Measured controls

The local [plan](protocol.json) at a33da5a followed access to the outcomes.
The verifier was recorded at 37d1ba6, the complete roster at 2b529b1 before
the issue command, and [public packets](packets.json) and [measurements](results.json)
at 40d2228. These local checkpoints have no external timestamp.

| Control | Observed |
|---|---:|
| Verified decisions on 40 public Weka runs across 20 tasks | 346 / 346 |
| Positive messages and abstentions | 249 and 97 |
| Opposite decisions possible under the old reachability check | 325 / 346 |
| Simple Boolean changes rejected | 346 / 346 |
| Valid opposite decisions on another enrollment rejected after repinning the report to the original enrollment | 325 / 325 |
| Single omissions changing the list digest | 346 / 346 |
| Missing abstentions included above | 97 / 97 |
| Same-size altered responses rejected by the separate JavaScript replay | 346 / 346 |

The counterclaims first passed against their own enrollment. The other
21 panels permit only abstention. These counts evaluate local controls,
not the probability of successful forgery or prevalence of dishonest judging.
The one-bit decisions and coverage are unchanged from 0.49. The two new
public JSON documents total 3,256,934 bytes across the 346 slots plus
predictions and transport framing. Outcome proof bodies range from 64 to
1,920 bytes on this archive. The 7,601 binary proofs total 972,928 bytes.
Rust tests check all 561 (d,t) combinations against the frozen forecast.

## Repeat against the original public files

With ReproCheck installed, reuse the [earlier download protocol](../conditional_gap/README.md).
Keep raw files and all newly generated private files outside the release.
The fresh run gives a different digest and proof bytes. Counts and byte
lengths are checked against the archived values.

```sh
T=$(mktemp -d)
python3 -B benchmarks/conditional_gap/acquire.py "$T/raw"
python3 -B "$F/experiment.py" audit "$B" "$T/raw" "$F" --root "$ROOT"
python3 -B "$F/experiment.py" enroll "$B" "$T/raw" "$T/run"
NEW=$(python3 -c 'import hashlib,sys
print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$T/run/roster.txt")
python3 -B "$F/experiment.py" issue "$B" "$T/raw" "$T/run" --root "$NEW"
python3 -B "$F/experiment.py" audit "$B" "$T/raw" "$T/run" --root "$NEW"
```

## Related systems and scope

[VerDP](https://haeberlen.cis.upenn.edu/papers/verdp-eurosys2015.pdf)
already joins private statistics with verifiable execution.
[Verifiable evaluations](https://arxiv.org/html/2402.02675v2#S6.SS3)
discuss private benchmarks with a shared hash.
[TRUCE](https://arxiv.org/html/2403.00393v2) studies private model evaluation.
This implementation applies established proof methods to the particular
conditional release rule and tests both decisions, including coverage of
the roster. No cryptographic priority or differential privacy is claimed.
