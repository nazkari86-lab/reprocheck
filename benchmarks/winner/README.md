# One robust winner under two simultaneous privacy constraints

This is an AI-assisted engineering and verification record for ReproCheck 0.53.0. It is a local retrospective experiment with public data. The project has no independent adjudication or priority claim.

## Scope

A judge has fixed public predictions from multiple models. A private key supplies one correct class per row. Exact hit count determines the winner. The judge may abstain or name a model. A name is allowed only if it remains the **unique** winner after arbitrary changes of the answers in any set of at most b public groups, including the empty set. Ties require abstention. Groups form a fixed partition. No ordering of classes or binary restriction is needed.

For any event E in the output alphabet of model names plus abstention, require

    Pr(X outputs E) ≤ r Pr(Y outputs E) + δ

in both directions for every pair of keys differing in a single row (r = 5/4) or in any subset of a single group (r = 2). Both constraints apply, with δ = 1/1,000,000 for each. In approximate differential privacy notation, epsilon is log r. Group changes here replace labels inside a public partition. The guarantee does not cover changing, inserting or removing prediction rows, group membership, metadata, training records, timing, file access, release history or the choice of what to evaluate. This is a single-message mathematical model. It does not require label independence or give pointwise posterior odds guarantees on every rare event. Delta is additive slack. The allowed probability of an incorrect or fragile name is zero.

With delta zero, every name would have zero probability on every key. For each name some key forbids it, and row changes connect the entire domain. This motivates the additive term. The earlier order-gap command concerns a different output and a different guarantee. The two studies are not comparable as utility scores.

## Exact pointwise probability

Fix a unique winner w. For every rival v compute the positive margin M of w over v. On any row with distinct predictions, the contribution to M is 1, 0 or −1. Relabeling the row to v's answer can lower M by 2, 1 or 0 respectively. On an agreement the decrease is zero. Sum these decreases within each group, sort in descending order and let P(k) denote the prefix sum through k groups, padded by zeros. All quantities in this paragraph depend on v.

The least number of group corrections that could end the strict lead is the first k with P(k) ≥ M, minimized over rivals. We call this the radius. Eligibility is exactly radius > b. The radius of a tie is recorded as zero.

**Mixed edit lemma.** A key at which naming w is forbidden can be reached with at most j group operations and i row operations if and only if for some rival

    P(j + b) + 2i ≥ M.

Necessity follows by appending at most b group corrections to the path to a forbidden key. The union of all changed groups contributes at most P(j + b) including repeat changes. Every remaining changed row contributes at most two. For sufficiency, select the largest j + b group losses. If they already suffice, stop when the margin is exhausted. Otherwise the remaining positive margin m is at most the number of remaining rows where w alone is correct against v. Indeed, the selected groups now contribute nonpositive margins and every other row contributes at most its indicator of such a win. Thus at least ceil(m/2) distinct drop-two rows remain available. Relabel these to v as well. Reserve up to b selected groups as final free corrections. The paid rows and paid groups are disjoint, so any order of the paid edits works. Extra operations can be omitted. This argument would need revision for overlapping groups, constrained alternative labels, or nonlinear scores.

**Propagation.** If p bounds the probability of w at one endpoint of an edge, the opposite endpoint has upper bound

    F_r(p) = min(1, r p + δ, 1 − (1 − p − δ)/r).

The last term follows by reversing the inequality on the complement. Each map is nondecreasing and at least the identity. Let D(0,0) = 0. For nonzero coordinate pairs use the smaller available term

    D(i,j) = min( F_1.25(D(i−1,j)), F_2(D(i,j−1)) ).

Read a path from the forbidden endpoint when propagating its zero. D minimizes over every order of the given steps. Deleting a step cannot increase its value. The mixed edit lemma gives the exact upper bound

    p*(x) = min over rivals v and j ≥ 0 of D(max(0,ceil((M−P(j+b))/2)), j).

Use zero when no name is eligible. The path argument bounds **every** sound mechanism. Any path to a forbidden key has counts that dominate one of these candidates. Conversely each candidate supplies a path in the minimizing order, possibly shortened by redundant steps.

**Attainment.** Release the eligible name with probability p* and otherwise abstain. For neighbors with the same eligible name, prefixing one edge to any optimal path from the other endpoint gives the required transfer bounds in both directions. These bound both possible singleton events. If the eligible names differ, or only one exists, every present name has probability at most δ by the direct edge to its forbidden region. The output distributions then have total variation distance at most δ, including the abstention mass. If neither endpoint is eligible both messages are constant. Thus all events satisfy both inequalities. This proves simultaneous pointwise maximality within this fixed soundness and adjacency model.

**Public ceiling.** For each target w choose its own column as the key. This maximizes every per-row margin against every v. For any fixed sequence of label replacements applied to that key and any other key, edited rows agree and untouched margins are at least as large under the self-key. Any path and correction that defeat w under the self-key also work on the other key, with redundant edits omitted. Hence p* for that name is maximized there. Duplicated columns cannot be named. Abstention is always reachable in the CLI domain, since one can choose an unused class per row and force all scores to zero. This explains the reachability check and the separate public preflight tool. The upper bounds for different names use different possible keys.

**Implementation.** Row-only and group-only probabilities saturate at 106 and 38 edits. The grid has 107 × 39 entries including the boundaries. For m models, n rows and g groups, a direct evaluation after grid preparation takes O(m(n + g log g)) work under these fixed budgets. The CLI uses exact rational arithmetic and samples once on a common lattice with denominator 10^6 × 20^106 × 2^38. The lattice includes all denominators by induction on each transfer. It requests a draw even for ties. The private witness lists zero-based rows, group IDs and the order from the original key toward ineligibility. At probability one there is no subunit bound to exhibit. The receipt is neither a signature nor proof that the judge sampled honestly. Never disclose the audit or reroll on a real private key.

## Why the shortcut fails

The examples/winner.json toy has 15 rows, three constant distinct columns, group sizes 3, 3 and nine singletons. Initially A is correct everywhere. With b = 1 the separate paths need five rows or three paid groups. Taking the smaller of their bounds gives 7 per million. Changing just row 6 to B lowers that shortcut to 3 per million. The row inequality would require 7 ≤ 1.25 × 3 + 1, which is false.

The valid bound is 3.8125 per million. Move rows 6 and 7 and group 0 to B. Another group correction, group 1, can now make B win. Along the three paid steps the exact caps per million are 3.8125, 2.25, 1 and 0. Changing the composition order can instead give 5.5 for the original key. Only the minimum over orders is justified. The interactive reader replays these steps.

## Evaluation

The [TabRepo study](https://arxiv.org/abs/2311.02971) and [archive description](https://github.com/autogluon/tabarena/blob/main/tabrepo.md) provide third-party predictions and answers. Protocol bf86c42 selected all 42 eligible active multiclass tasks by metadata. Fold 0 predictions in dc0d8ec preceded test label retrieval and grouped scores in e1a7856. The source version is 2023_11_14. Earlier work had already cached the aggregate performance table and metadata. These local commits have no independent timestamp. No outside human blind experiment took place. Public benchmark artifacts do not certify private deployment.

One KNeighbors configuration was unavailable for connect-4, dna, kropt, led24 and splice. All other 37 tasks were retained for both panels, totaling 89,028 distinct test positions as counted within datasets. Neither tasks nor panels are assumed independent. Each task carries equal weight. Group assignments use hash order in blocks of eight, including the last partial block. Stress mode sorts first on the three predicted classes. Both partitions are simulations. These are not patient or institution IDs.

The main panel compares CatBoost, RandomForest and NeuralNetTorch. The diverse panel compares CatBoost, LinearModel and KNeighbors. Exact configuration IDs, metadata hashes and selection logic are in protocol.json and inputs.py. The shortcut column below violates the joint constraint in general and is excluded from the valid competitors.

| Panel and regime | Joint % | Common % | Weighted % | Shortcut % | Eligible | Joint beats weighted | Shortcut too high |
|---|---:|---:|---:|---:|---:|---:|---:|
| Main, b=1 | 7.85194 | 4.90851 | 7.73238 | 8.90563 | 20 | 10 | 8 |
| Diverse, b=1 | 19.33055 | 11.75102 | 19.28372 | 20.01795 | 29 | 17 | 15 |
| Main, b=0 | 8.39979 | 5.01070 | 8.28056 | 9.80987 | 34 | 11 | 14 |
| Diverse, b=0 | 19.77601 | 12.01037 | 19.68820 | 21.38364 | 33 | 17 | 17 |
| Main, stress | 2.55077 | 0.00180 | 2.54791 | 2.55502 | 15 | 8 | 4 |
| Diverse, stress | 14.94794 | 3.19745 | 14.92890 | 14.94876 | 22 | 19 | 2 |

The common rule counts a group as one row. The weighted comparator minimizes i + tj on the same frontier for each t in 1 through 4. The single-step multiplier r is 1.25 for t ≤ 3 and 1.189 for t = 4. Divide δ by the sum of the first t powers of r starting with 1. Applying the resulting transfer t times respects the group budget because r^t ≤ 2 and the accumulated additive term is at most δ. Weighted distance changes by at most the corresponding edge cost. The pointwise maximum of the four curves still satisfies the transfer inequalities by monotonicity, with the same boundary argument for distinct names. No separate choice of t is disclosed.

The prespecified gain of two percentage points over the common rule was reached on both panels. Removing one most favorable task leaves +0.815 and +5.048 points respectively. The advantage over the weighted rule is small at +0.120 and +0.047 points. On Traffic_violations the main panel shortcut would allow 35.03% versus a joint maximum of 10.57%. No win rate in this record measures prediction accuracy.

An exploratory check using predictions alone finds that 19 main and 17 diverse tasks have maximum disclosure probability below 1% for **every** key. Even choosing the best possible key separately on each task would give averages of at most 45.4363% and 53.3388%. A 50% release chance requires at least 53 paid edits on the row-only path and 19 on the group-only path. These necessary conditions are insufficient when mixed paths bind.

## Verification and provenance

The first log loss reconciliation in 33f5866 retained 31 discrepancies above 0.001 out of 185 model-task pairs. Maximum error was 0.12644. The stored columns are archive reference, direct loss with a 1e-15 floor, 1e-7 floor and number of true-label zeros. The post-hoc precision.py diagnostic clips to [2^−23, 1−2^−23] then normalizes each row. Keeping direct losses for the first three models and using that diagnostic for LinearModel and KNeighbors reduces maximum error to 9.38e-8 at the recorded precision. This model-dependent reconciliation was chosen after observing errors. It is a consistency check without proof of the upstream implementation. No decisions or endpoints were changed. The acquisition helper now puts the shared import directory second to prevent a name collision with a binary-only outcomes module.

From the repository root the following checks require only Python 3.11 or later. The first command checks the pinned files, rederives all results using an integer lattice, and separately solves the full key graph on tiny instances. The second needs only public predictions. An exported three-model panel can be supplied with --panel and --corrections.

```sh
python3 -I -S -B benchmarks/winner/verify.py
python3 -I -S -B benchmarks/winner/preflight.py
python3 -I -S -B benchmarks/winner/preflight.py --panel examples/winner.json
```

The graph oracle covers three models, three rows, three possible labels, all five row patterns up to independent class permutations, all five partitions and b in {0,1}. It solves the forbidden-name propagation graph directly, compares 33,750 optima and checks 621,000 directed inequalities using the sum of positive singleton excesses, the worst event. These small cases supplement the proof. Grouped hits suffice to replay the published caps. To check that those hits really follow from the third-party labels, rebuild from the archived bytes with curl, PyArrow and ReproCheck installed. Supply a new working directory. SHA-256 checks pin the catalog, range slices, score table and answers. No external code is executed.

```sh
D=winner-replay
python3 -B benchmarks/winner/inputs.py "$D/public"
python3 -B benchmarks/winner/outcomes.py "$D/truth"
python3 -B benchmarks/winner/evaluate.py "$D" "$D"
python3 -B benchmarks/winner/precision.py "$D"
python3 -B benchmarks/winner/check_wheel.py "$D"
```

The last check evaluates the installed API on 222 observed configurations and 666 self-keys. The reader recomputes optimal and separate probabilities and radii from grouped hits. Its weighted controls come from the pinned report. Source files in this directory were developed with AI assistance. The graph oracle is a separate implementation inside the same project.

## Prior work and scope of contribution

The transfer recurrence appears in [Desfontaines et al., Lemma 1](https://petsymposium.org/popets/2022/popets-2022-0017.pdf). [Gu and Cai, Section 2.2](https://arxiv.org/html/2610.05867#S2.SS2) give a saturated release rule for stable selectors. Strongest graph path constraints are studied in [Heterogeneous Differential Privacy via Graphs](https://arxiv.org/abs/2203.15429) and [Optimal Binary Differential Privacy via Graphs](https://arxiv.org/abs/2310.20486). The implementation here combines fixed multiclass hit counts, simultaneous row and block constraints, free group corrections, an explicit mixed edit frontier and a label-free ceiling. This review does not establish that this combination is new in the literature.
