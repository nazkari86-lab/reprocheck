from __future__ import annotations

import argparse
import csv
import ipaddress
import json
import sys
from pathlib import Path

from .ablation import ablation_passed, run_evidence_ablation
from .audit import run_audit
from .batch import run_project_check
from .benchmark import run_controlled_benchmark
from .certificate import verify_certificate_file
from .evidence_graph import render_mermaid
from .evidence_trial import (
    build_trial_sample,
    lock_trial_gold,
    prepare_trial_review,
    register_evidence_trial,
    score_evidence_trial,
    validate_trial_sample,
    verify_evidence_trial_registration,
)
from .external_review import prepare_external_review, score_external_review
from .holdout_registration import (
    register_external_holdout,
    verify_external_holdout_registration,
)
from .human_study import (
    issue_human_study_packet,
    prepare_human_study_master,
    score_human_study,
    verify_human_study_master,
    verify_human_study_public_lock,
)
from .ml_baselines import train_sparse_logistic, write_sparse_logistic_model
from .ml_calibration import CalibrationResult, calibrate_selective_thresholds
from .ml_contracts import SelectiveThresholds, canonical_contract_json
from .ml_dataset import load_ml_dataset
from .ml_evaluation import evaluate_frozen_selective
from .ml_split import build_owner_disjoint_split, cross_split_leakage
from .ml_transformer import TransformerConfig, train_transformer
from .render import render_html
from .study import run_real_artifact_study, study_passed
from .version import __version__
from .witness import build_witness_file, verify_witness_file
from .witness_benchmark import run_witness_benchmark, witness_benchmark_passed
from .witness_source_benchmark import (
    run_witness_source_benchmark,
    witness_source_benchmark_passed,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reprocheck")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    triage = subparsers.add_parser("review-triage", help="rank sensitive paired comparisons")
    triage.add_argument("--scores", type=Path, required=True)
    codes = subparsers.add_parser(
        "class-audit", help="check numeric class vocabularies before scoring"
    )
    codes.add_argument("--rows", type=Path, required=True)
    codes.add_argument("--classes", type=int, required=True)
    order_share = subparsers.add_parser(
        "order-share", help="prove a ranked prefix by opening whole batches"
    )
    order_check = subparsers.add_parser(
        "order-verify", help="check a ranked prefix against public counts"
    )
    for ordering in (order_share, order_check):
        ordering.add_argument("--scores", type=Path, required=True)
        ordering.add_argument("--folder", type=Path, required=True)
    order_share.add_argument("--labels", type=Path, required=True)
    order_share.add_argument("--top", type=int, required=True)
    order_share.add_argument("--policy", required=True)
    order_share.add_argument("--proposal", type=Path)
    order_share.add_argument("--extra-plan", type=Path)
    order_check.add_argument("--audit", action="store_true")
    order_check.add_argument("--sha256", required=True)
    live = subparsers.add_parser(
        "order-review", help="certify a prefix or request a decisive row without exclusion counts"
    )
    live.add_argument("--scores", type=Path, required=True)
    live.add_argument("--reviewed", type=Path)
    live.add_argument("--top", type=int, required=True)
    live.add_argument("--sha256")
    repair_order = subparsers.add_parser(
        "order-repair", help="prove a corrected ranking with a minimum subset of updated grades"
    )
    repair_order.add_argument("--scores", type=Path, required=True)
    repair_order.add_argument("--changes", type=Path, required=True)
    repair_order.add_argument("--updates", type=Path)
    repair_order.add_argument("--publish", type=Path)
    repair_order.add_argument("--top", type=int, required=True)
    repair_order.add_argument("--sha256")
    keys = subparsers.add_parser(
        "order-keys", help="check an ordered prefix for every permitted joint answer key"
    )
    keys.add_argument("--panel", type=Path, required=True)
    keys.add_argument("--options", type=Path, required=True)
    keys.add_argument("--top", type=int, required=True)
    keys.add_argument("--sha256")
    radius_cmd = subparsers.add_parser(
        "order-radius", help="bound arbitrary partial answer assignments compatible with a prefix"
    )
    radius_cmd.add_argument("--panel", type=Path, required=True)
    radius_cmd.add_argument("--witness", type=Path, required=True)
    radius_cmd.add_argument("--top", type=int, required=True)
    radius_cmd.add_argument("--sha256")
    overlap = subparsers.add_parser(
        "order-overlap", help="count complete answer keys compatible with two public rankings"
    )
    overlap.add_argument("--views", type=Path, required=True)
    overlap.add_argument("--sha256")
    planner = subparsers.add_parser(
        "order-plan", help="choose two publication depths before seeing their rankings"
    )
    planner.add_argument("--tables", type=Path, required=True)
    planner.add_argument(
        "--max-extra-milli",
        type=int,
        default=1000,
        help="expected extra guesses in thousandths of one hit, under both priors",
    )
    planner.add_argument(
        "--max-forced",
        type=int,
        default=0,
        help="maximum forced answers over all possible rankings",
    )
    planner.add_argument("--sha256", help="expected SHA-256 of public input bytes")
    errata = subparsers.add_parser(
        "order-errata", help="find the smallest fixed review set for all ranking comparisons"
    )
    errata.add_argument("--panel", type=Path, required=True)
    errata.add_argument("--sha256", help="required canonical panel hash")
    errata.add_argument("--check", type=Path, help="recompute a complete public errata audit")
    swap = subparsers.add_parser(
        "order-swap", help="certify an ordered top k with selective reversed judgments"
    )
    swap.add_argument("--panel", type=Path, required=True)
    swap.add_argument("--policy", choices=("sided", "neutral", "loss", "peers"), default="sided")
    swap.add_argument("--sha256", help="expected canonical panel hash")
    swap.add_argument("--reverse", type=Path, help="replay a fixed, complete reverse table")
    swap.add_argument("--session", type=Path, help="resume ordered answers")
    swap.add_argument("--reply", nargs=3, metavar=("MODEL", "UID", "CODE"))
    swap.add_argument("--save", type=Path, help="write the sparse session to a new file")
    swap.add_argument("--check", type=Path, help="recompute a report, including completion state")
    weight = subparsers.add_parser(
        "order-weight", help="certify the ordered top k for every decisive weight from 1 through 3"
    )
    weight.add_argument("--panel", type=Path, required=True)
    weight.add_argument("--policy", choices=("loss", "neutral"), default="loss")
    weight.add_argument("--sha256", help="expected canonical panel hash")
    weight.add_argument("--reverse", type=Path, help="replay a fixed, complete reverse table")
    weight.add_argument("--session", type=Path, help="resume ordered answers")
    weight.add_argument("--reply", nargs=3, metavar=("MODEL", "UID", "CODE"))
    weight.add_argument("--save", type=Path, help="write the sparse session to a new file")
    weight.add_argument("--check", type=Path, help="recompute a report, including completion state")
    weight.add_argument("--reuse", type=Path, help="reuse one compatible order-swap log")
    session = subparsers.add_parser(
        "order-session", help="review one shared question at a time until all rankings are fixed"
    )
    session.add_argument("--panel", type=Path, required=True)
    session.add_argument(
        "--one-error",
        action="store_true",
        help="tolerate one wrong reply over the entire session, fair prior",
    )
    session.add_argument(
        "--ballots",
        type=int,
        help="strict majority over 1 to 101 fixed votes, one wrong reading allowed",
    )
    session.add_argument("--sha256", help="expected canonical panel hash")
    session.add_argument("--policy", choices=("adaptive", "priority", "minimax"))
    session.add_argument(
        "--percent", type=int, help="common design probability of applying an edit, 1 to 99"
    )
    session.add_argument("--session", type=Path, help="resume a strict ordered decision file")
    session.add_argument(
        "--decide",
        nargs=2,
        metavar=("ID", "ACTION"),
        help="ID keep/apply, or ID:SLOT support/oppose in ballot mode",
    )
    session.add_argument("--save", type=Path, help="write decisions to a new file")
    session.add_argument("--check", type=Path, help="verify a complete exported report")
    multi = subparsers.add_parser(
        "order-translations", help="audit shared answer keys and local translation exceptions"
    )
    multi.add_argument("--panel", type=Path, required=True)
    multi.add_argument("--common", type=int, default=1, help="number of source key edits")
    multi.add_argument("--local", type=int, default=0, help="extra language-specific overrides")
    multi.add_argument("--sha256", help="required canonical panel hash")
    multi.add_argument("--check", type=Path, help="recompute a public sensitivity audit")
    winner = subparsers.add_parser(
        "order-winner", help="release a robust winner under row and block privacy budgets"
    )
    winner.add_argument("--panel", type=Path, required=True)
    winner.add_argument("--corrections", type=int, default=1)
    winner.add_argument("--sha256", help="expected SHA-256 of the canonical panel")
    action = winner.add_mutually_exclusive_group()
    action.add_argument("--release", type=Path, help="private key for one release")
    action.add_argument("--audit", type=Path, help="PRIVATE diagnostics from a key, never publish")
    action.add_argument("--check", type=Path, help="check public receipt reachability only")
    gap = subparsers.add_parser(
        "order-gap", help="bound conditional odds for one undirected hit-gap claim"
    )
    gap.add_argument("--panel", type=Path, required=True)
    gap.add_argument("--known", type=int, default=1, help="maximum number of known truth bits")
    gap.add_argument(
        "--min-gap", type=int, default=2, help="minimum certified absolute difference in hits"
    )
    gap.add_argument("--factor", default="5/4", help="maximum multiplier of odds, for example 5/4")
    gap.add_argument(
        "--prior-denominator",
        type=int,
        choices=(3, 6, 10),
        help="allow independent priors from 1/q to 1-1/q (default q=3)",
    )
    gap.add_argument(
        "--whole-test",
        choices=("main", "smaller", "example"),
        help="use a complete test under conditional uncertainty assumptions, up to 20000 rows",
    )
    gap.add_argument("--sha256", help="expected SHA-256 of public input bytes")
    gap.add_argument(
        "--private-coin",
        choices=("preserve", "unrestricted"),
        help="optimize one randomized bit at the default settings, optionally keeping every deterministic positive",
    )
    mode = gap.add_mutually_exclusive_group()
    mode.add_argument("--release", type=Path, help="read private labels and emit one bit")
    mode.add_argument("--check", type=Path, help="check whether a receipt is reachable")
    stop = subparsers.add_parser(
        "order-stop", help="account for information in the decision to shorten a ranking"
    )
    stop.add_argument("--panel", type=Path, required=True)
    stop.add_argument(
        "--pool", action="store_true", help="allow pooling entire sibling branches at a stop"
    )
    stop.add_argument("--sha256", help="expected SHA-256 of public input bytes")
    stop.add_argument(
        "--ties-only",
        action="store_true",
        help="use --max-gain to select fixed score equality questions instead of ranks",
    )
    stop.add_argument(
        "--also-uniform", action="store_true", help="apply --max-gain to uniform MAP too"
    )
    stop.add_argument(
        "--max-gain",
        type=int,
        help="pool with a worst-case cap on extra vote-MAP hits (2-4 models, 1-32 rows)",
    )
    stop.add_argument(
        "--half", action="store_true", help="retain at least half of each prior label probability"
    )
    action = stop.add_mutually_exclusive_group()
    action.add_argument(
        "--release", type=Path, help="private labels file, print only the public tree leaf"
    )
    action.add_argument(
        "--check", type=Path, help="check if a publication is permitted by the tree"
    )
    for name, help_text in (
        ("link-bounds", "certify hit differences under unknown within-block row matching"),
        ("link-verify", "check both matching bounds without optimization"),
    ):
        links = subparsers.add_parser(name, help=help_text)
        links.add_argument("--rows", type=Path, required=True)
        links.add_argument("--proof", type=Path, required=True)
    stress = subparsers.add_parser(
        "link-stress", help="bound paired gaps with up to k blocks independently permuted"
    )
    stress.add_argument("--rows", type=Path, required=True)
    for name, help_text in (
        ("table-match", "find a correspondence between prediction matrices"),
        ("table-verify", "verify a correspondence against both original files"),
    ):
        table_parser = subparsers.add_parser(name, help=help_text)
        for option in ("--left", "--right", "--proof"):
            table_parser.add_argument(option, type=Path, required=True)
    rescore = subparsers.add_parser(
        "review-rescore", help="certify a pair under revised label sets"
    )
    rescore.add_argument("--rows", type=Path, required=True)
    share = subparsers.add_parser("review-share", help="open just enough exclusion flags")
    verify_review = subparsers.add_parser(
        "review-verify", help="verify opened flags and a public lower bound"
    )
    for command in (share, verify_review):
        command.add_argument("--scores", type=Path, required=True)
        command.add_argument("--folder", type=Path, required=True)
    share.add_argument("--labels", type=Path, required=True)
    share.add_argument("--policy", required=True)
    share.add_argument("--top", type=int, required=True)
    share.add_argument("--hide", type=Path, help="optional list of IDs to withhold, one per line")
    verify_review.add_argument("--sha256", required=True)
    verify_review.add_argument("--weights", type=Path)
    minimum = subparsers.add_parser("review-minimum", help="ask for a row or emit a minimum proof")
    minimum.add_argument("--scores", type=Path, required=True)
    minimum.add_argument("--pair", nargs=2, required=True, metavar=("A", "B"))
    minimum.add_argument("--labels", type=Path, help="partial or complete item_id,exclude CSV")
    draw = subparsers.add_parser("review-draw", help="freeze a random exclusion audit")
    draw.add_argument("--scores", type=Path, required=True)
    draw.add_argument("--budget", type=int, required=True)
    draw.add_argument("--policy", required=True, help="fixed rule for excluding a question")
    draw.add_argument("--priority", type=Path, help="fixed list of IDs, one per line")
    draw.add_argument("--method", choices=("global", "joint"), default="global")
    draw.add_argument("--folder", type=Path, required=True, help="new output directory")
    check = subparsers.add_parser("review-check", help="certify against one complete review")
    check.add_argument("--scores", type=Path, required=True)
    check.add_argument("--folder", type=Path, required=True)
    check.add_argument("--sha256", required=True, help="trusted plan digest saved before review")
    keys = subparsers.add_parser("key-bounds", help="bound paired decisions over shared keys")
    keys.add_argument("--rows", type=Path, required=True, help="CSV with possible A-D keys")
    keys.add_argument("--alpha", default="0.05")
    grades = subparsers.add_parser("grade-audit", help="check consistency of item-level scoring")
    grades.add_argument(
        "--rows", type=Path, required=True, help="item_id,model_id,answer,score CSV"
    )
    grades.add_argument("--pair", nargs=2, metavar=("A", "B"))
    grades.add_argument("--alpha", default="0.05")
    compare = subparsers.add_parser("compare", help="certify a paired accuracy test")
    compare.add_argument("--left", type=Path, help="A predictions with item_id, y_true, y_pred")
    compare.add_argument("--right", type=Path, help="B predictions on the same item IDs")
    compare.add_argument("--scores", type=Path, help="CSV with item_id, correct_a, correct_b")
    compare.add_argument("--context", required=True, help="model names, benchmark and test split")
    compare.add_argument(
        "--reports",
        nargs=2,
        type=Path,
        metavar=("A", "B"),
        help="audit both source reports and bind them to the comparison",
    )
    compare.add_argument("--alpha", default="0.05")
    compare.add_argument("--output-dir", type=Path, default=Path("outputs/comparison"))

    bounds = subparsers.add_parser("compare-bounds", help="check what exact totals alone imply")
    bounds.add_argument("--items", type=int, required=True)
    bounds.add_argument("--correct-a", type=int, required=True)
    bounds.add_argument("--correct-b", type=int, required=True)
    bounds.add_argument("--alpha", default="0.05")

    partial = subparsers.add_parser("compare-missing", help="bound the effect of unscored items")
    partial.add_argument(
        "--scores", required=True, type=Path, help="paired CSV, ? for unknown scores"
    )
    partial.add_argument("--alpha", default="0.05")

    paired_verify = subparsers.add_parser("verify-comparison", help="verify a minimum row proof")
    paired_verify.add_argument(
        "--anchor", required=True, type=Path, help="trusted public totals and root"
    )
    paired_verify.add_argument("--witness", required=True, type=Path)
    paired_verify.add_argument(
        "--audits",
        nargs=2,
        type=Path,
        metavar=("A", "B"),
        help="also check the two linked audit reports in order",
    )

    audit = subparsers.add_parser("audit", help="audit a report and its evidence")
    audit.add_argument("--report", type=Path, required=True)
    audit.add_argument("--report-selector", help="dotted selector for a JSON report")
    audit.add_argument("--notebook", type=Path)
    audit.add_argument("--metrics", type=Path)
    audit.add_argument(
        "--metrics-selector",
        help="dotted JSON selector or column=value filter for a wide CSV",
    )
    audit.add_argument(
        "--detections",
        type=Path,
        help="JSON with images, ground_truth boxes, and prediction boxes",
    )
    audit.add_argument(
        "--artifact",
        action="append",
        default=[],
        type=_artifact_spec,
        metavar="ROLE=PATH",
        help="additional model, config, lockfile, or evidence artifact",
    )
    audit.add_argument("--predictions", type=Path)
    audit.add_argument("--train", type=Path)
    audit.add_argument("--test", type=Path)
    audit.add_argument("--label-column")
    audit.add_argument("--group-column")
    audit.add_argument("--identity-columns", help="comma-separated CSV columns")
    audit.add_argument("--text-column", help="column used for heuristic near-duplicate search")
    audit.add_argument("--near-threshold", type=float, default=0.8)
    audit.add_argument(
        "--near-method",
        choices=["hybrid_lexical_v1", "ordered_tokens_v1", "token_jaccard"],
        default="hybrid_lexical_v1",
    )
    audit.add_argument("--positive-label")
    audit.add_argument(
        "--prediction-task",
        choices=["classification", "regression"],
        default="classification",
    )
    audit.add_argument("--average", choices=["auto", "binary", "macro", "weighted"], default="auto")
    audit.add_argument("--tolerance", type=float, default=0.005)
    audit.add_argument(
        "--metric-tolerance",
        action="append",
        default=[],
        type=_metric_tolerance_spec,
        metavar="METRIC=VALUE",
        help="override the absolute claim-comparison tolerance for a metric",
    )
    audit.add_argument("--output", type=Path, default=Path("outputs/audit.json"))
    audit.add_argument("--html", type=Path)

    check = subparsers.add_parser("check", help="audit all experiments in a project manifest")
    check.add_argument("manifest", type=Path, nargs="?", default=Path("reprocheck.json"))
    check.add_argument("--output-dir", type=Path, default=Path("outputs/reprocheck"))
    check.add_argument("--html", action="store_true", help="also render one HTML report per audit")

    demo = subparsers.add_parser("demo", help="run the bundled reproducibility example")
    demo.add_argument("--output-dir", type=Path, default=Path("outputs"))

    serve = subparsers.add_parser("serve", help="start the local web application")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--allow-network",
        action="store_true",
        help="explicitly allow a non-loopback bind without authentication or TLS",
    )

    verify = subparsers.add_parser("verify", help="verify report and optional source checksums")
    verify.add_argument("--certificate", type=Path, required=True)
    verify.add_argument("--artifact-dir", type=Path)

    graph = subparsers.add_parser("graph", help="export a certificate evidence graph")
    graph.add_argument("--certificate", type=Path, required=True)
    graph.add_argument("--output", type=Path, default=Path("outputs/evidence-graph.mmd"))
    graph.add_argument("--format", choices=["mermaid", "json"], default="mermaid")

    witness = subparsers.add_parser(
        "witness", help="build a canonical minimal contradiction witness"
    )
    witness.add_argument("--certificate", type=Path, required=True)
    witness.add_argument("--finding-index", type=int, required=True)
    witness.add_argument("--artifact-dir", type=Path)
    witness.add_argument("--output", type=Path, default=Path("outputs/witness.json"))

    verify_witness = subparsers.add_parser(
        "verify-witness", help="independently verify a minimal contradiction witness"
    )
    verify_witness.add_argument("--witness", type=Path, required=True)
    verify_witness.add_argument("--certificate", type=Path, required=True)
    verify_witness.add_argument("--artifact-dir", type=Path)

    witness_benchmark = subparsers.add_parser(
        "witness-benchmark", help="compare full, local, and exact witness representations"
    )
    witness_benchmark.add_argument(
        "--output", type=Path, default=Path("outputs/witness-benchmark.json")
    )
    witness_benchmark.add_argument("--repeats", type=int, default=25)

    witness_source = subparsers.add_parser(
        "witness-source-benchmark",
        help="run the stratified 30-case source-derived witness benchmark",
    )
    witness_source.add_argument("--protocol", type=Path, required=True)
    witness_source.add_argument(
        "--output",
        type=Path,
        default=Path("outputs/witness-source-benchmark.json"),
    )

    holdout_register = subparsers.add_parser(
        "holdout-register", help="immutably bind an external holdout protocol to an evaluator"
    )
    holdout_register.add_argument("--protocol", type=Path, required=True)
    holdout_register.add_argument("--evaluator", type=Path, required=True)
    holdout_register.add_argument("--output", type=Path, required=True)

    holdout_verify = subparsers.add_parser(
        "holdout-verify-registration", help="verify an unexecuted external holdout lock"
    )
    holdout_verify.add_argument("--registration", type=Path, required=True)
    holdout_verify.add_argument("--protocol", type=Path, required=True)
    holdout_verify.add_argument("--evaluator", type=Path, required=True)

    trial_register = subparsers.add_parser(
        "trial-register", help="immutably register an evidence trial"
    )
    trial_register.add_argument("--protocol", type=Path, required=True)
    trial_register.add_argument("--evaluator", type=Path, required=True)
    trial_register.add_argument("--acquisition", type=Path, required=True)
    trial_register.add_argument("--source-config", type=Path, required=True)
    trial_register.add_argument("--analysis", type=Path, required=True)
    trial_register.add_argument("--exclusions", type=Path, required=True)
    trial_register.add_argument("--output", type=Path, required=True)

    trial_verify = subparsers.add_parser(
        "trial-verify-registration", help="verify every frozen evidence-trial artifact"
    )
    trial_verify.add_argument("--registration", type=Path, required=True)
    trial_verify.add_argument("--protocol", type=Path, required=True)
    trial_verify.add_argument("--evaluator", type=Path, required=True)
    trial_verify.add_argument("--acquisition", type=Path, required=True)
    trial_verify.add_argument("--source-config", type=Path, required=True)
    trial_verify.add_argument("--analysis", type=Path, required=True)
    trial_verify.add_argument("--exclusions", type=Path, required=True)

    trial_sample = subparsers.add_parser(
        "trial-validate-sample", help="apply the preregistered evidence-trial sample gate"
    )
    trial_sample.add_argument("--protocol", type=Path, required=True)
    trial_sample.add_argument("--sample", type=Path, required=True)
    trial_sample.add_argument("--exclusions", type=Path, required=True)

    trial_build_sample = subparsers.add_parser(
        "trial-build-sample", help="bind independent source-only claim enrollment to candidates"
    )
    trial_build_sample.add_argument("--candidates", type=Path, required=True)
    trial_build_sample.add_argument("--enrollment", type=Path, required=True)
    trial_build_sample.add_argument("--output", type=Path, required=True)

    trial_review = subparsers.add_parser(
        "trial-prepare-review", help="prepare a label-hidden evidence-trial packet"
    )
    trial_review.add_argument("--sample", type=Path, required=True)
    trial_review.add_argument("--output-dir", type=Path, required=True)

    trial_gold = subparsers.add_parser(
        "trial-lock-gold", help="lock two independent reviews and adjudication"
    )
    trial_gold.add_argument("--review-dir", type=Path, required=True)
    trial_gold.add_argument("--reviewer", type=Path, action="append", required=True)
    trial_gold.add_argument("--adjudication", type=Path)
    trial_gold.add_argument("--output", type=Path, required=True)

    trial_score = subparsers.add_parser("trial-score", help="score one frozen evidence trial")
    trial_score.add_argument("--protocol", type=Path, required=True)
    trial_score.add_argument("--registration", type=Path, required=True)
    trial_score.add_argument("--gold", type=Path, required=True)
    trial_score.add_argument(
        "--arm", action="append", type=_named_path, required=True, metavar="NAME=PATH"
    )
    trial_score.add_argument("--bootstrap-samples", type=int, default=5_000)
    trial_score.add_argument("--output", type=Path, required=True)

    human_prepare = subparsers.add_parser(
        "human-study-prepare", help="prepare an immutable unexecuted crossover master kit"
    )
    human_prepare.add_argument("--protocol", type=Path, required=True)
    human_prepare.add_argument("--output-dir", type=Path, required=True)

    human_verify = subparsers.add_parser(
        "human-study-verify", help="verify an immutable unexecuted human-study master"
    )
    human_verify.add_argument("--master-dir", type=Path, required=True)
    human_verify.add_argument("--protocol", type=Path)
    human_verify.add_argument(
        "--public-lock-only",
        action="store_true",
        help="verify only the committed manifest and protocol when private gold is unavailable",
    )

    human_issue = subparsers.add_parser(
        "human-study-issue", help="issue a counterbalanced packet after recorded approval"
    )
    human_issue.add_argument("--master-dir", type=Path, required=True)
    human_issue.add_argument("--participant-code", required=True)
    human_issue.add_argument("--approval-reference", required=True)
    human_issue.add_argument("--output-dir", type=Path, required=True)

    human_score = subparsers.add_parser(
        "human-study-score", help="score frozen consented participant responses"
    )
    human_score.add_argument("--master-dir", type=Path, required=True)
    human_score.add_argument("--response", type=Path, action="append", required=True)
    human_score.add_argument("--output", type=Path, required=True)

    keygen = subparsers.add_parser("keygen", help="generate an encrypted Ed25519 signing key")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--public-key", type=Path, required=True)
    keygen.add_argument("--password-env", default="REPROCHECK_KEY_PASSWORD")

    sign = subparsers.add_parser("sign", help="create a detached Ed25519 certificate signature")
    sign.add_argument("--certificate", type=Path, required=True)
    sign.add_argument("--private-key", type=Path, required=True)
    sign.add_argument("--output", type=Path)
    sign.add_argument("--password-env", default="REPROCHECK_KEY_PASSWORD")

    verify_signature = subparsers.add_parser(
        "verify-signature", help="verify a signature against a trusted Ed25519 public key"
    )
    verify_signature.add_argument("--certificate", type=Path, required=True)
    verify_signature.add_argument("--signature", type=Path, required=True)
    verify_signature.add_argument("--public-key", type=Path, required=True)
    verify_signature.add_argument("--artifact-dir", type=Path)

    benchmark = subparsers.add_parser("benchmark", help="run controlled defect benchmark")
    benchmark.add_argument("--output", type=Path, default=Path("outputs/benchmark.json"))

    ablation = subparsers.add_parser(
        "ablation", help="compare report, evidence, artifact, and graph audit layers"
    )
    ablation.add_argument("--output", type=Path, default=Path("outputs/evidence-ablation.json"))

    review_prepare = subparsers.add_parser(
        "review-prepare", help="prepare a label-hidden external annotation packet"
    )
    review_prepare.add_argument(
        "--corpus", type=Path, default=Path("benchmarks/holdout_v07_artifacts")
    )
    review_prepare.add_argument(
        "--output-dir", type=Path, default=Path("outputs/external-review-kit")
    )
    review_prepare.add_argument("--sample-artifacts", type=int, default=16)

    review_score = subparsers.add_parser(
        "review-score", help="score two frozen independent external reviews"
    )
    review_score.add_argument("--gold", type=Path, required=True)
    review_score.add_argument("--reviewer", type=Path, action="append", required=True)
    review_score.add_argument(
        "--output", type=Path, default=Path("outputs/external-review-result.json")
    )

    study = subparsers.add_parser("study", help="run the frozen real-artifact study")
    study.add_argument("--corpus", type=Path, default=Path("benchmarks/real_artifacts"))
    study.add_argument("--output", type=Path, default=Path("outputs/real-study.json"))
    study.add_argument("--repeats", type=int, default=3)
    study.add_argument("--bootstrap-samples", type=int, default=5_000)
    study.add_argument(
        "--report-only",
        action="store_true",
        help="write the score without treating unmet research criteria as a command failure",
    )

    ml_corpus = subparsers.add_parser(
        "ml-corpus-validate", help="verify provenance, annotations, and source hashes"
    )
    ml_corpus.add_argument("--corpus", type=Path, required=True)
    ml_corpus.add_argument("--annotations", type=Path, required=True)
    ml_corpus.add_argument("--sources-root", type=Path, required=True)

    ml_split = subparsers.add_parser(
        "ml-split", help="create an owner-disjoint train/validation/test split"
    )
    ml_split.add_argument("--corpus", type=Path, required=True)
    ml_split.add_argument("--annotations", type=Path, required=True)
    ml_split.add_argument("--sources-root", type=Path, required=True)
    ml_split.add_argument("--seed", type=int, default=1729)
    ml_split.add_argument("--near-threshold", type=float, default=0.90)
    ml_split.add_argument("--output", type=Path, required=True)

    ml_train = subparsers.add_parser(
        "ml-train", help="train a transparent baseline or optional multilingual model"
    )
    ml_train.add_argument("--rows", type=Path, required=True)
    ml_train.add_argument("--corpus-sha256", required=True)
    ml_train.add_argument("--split-sha256", required=True)
    ml_train.add_argument("--model", choices=["sparse", "transformer"], default="sparse")
    ml_train.add_argument("--output", type=Path, required=True)
    ml_train.add_argument("--seed", type=int, default=1729)

    ml_calibrate = subparsers.add_parser(
        "ml-calibrate", help="freeze a selective threshold using validation rows only"
    )
    ml_calibrate.add_argument("--records", type=Path, required=True)
    ml_calibrate.add_argument("--corpus-sha256", required=True)
    ml_calibrate.add_argument("--split-sha256", required=True)
    ml_calibrate.add_argument("--model-sha256", required=True)
    ml_calibrate.add_argument("--minimum-decisions", type=int, default=20)
    ml_calibrate.add_argument("--minimum-owners", type=int, default=10)
    ml_calibrate.add_argument("--output", type=Path, required=True)

    ml_evaluate = subparsers.add_parser(
        "ml-evaluate", help="evaluate a frozen calibration on test or prospective rows"
    )
    ml_evaluate.add_argument("--records", type=Path, required=True)
    ml_evaluate.add_argument("--calibration", type=Path, required=True)
    ml_evaluate.add_argument("--phase", choices=["test", "prospective"], required=True)
    ml_evaluate.add_argument("--bootstrap-samples", type=int, default=1_000)
    ml_evaluate.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in (
        "compare",
        "compare-bounds",
        "compare-missing",
        "verify-comparison",
        "grade-audit",
        "key-bounds",
        "class-audit",
        "order-share",
        "order-verify",
        "order-review",
        "order-repair",
        "order-keys",
        "order-radius",
        "order-overlap",
        "order-plan",
        "order-stop",
        "order-gap",
        "order-winner",
        "order-translations",
        "order-errata",
        "order-swap",
        "order-weight",
        "order-session",
        "link-bounds",
        "link-verify",
        "link-stress",
        "table-match",
        "table-verify",
        "review-rescore",
        "review-draw",
        "review-check",
        "review-minimum",
        "review-triage",
        "review-share",
        "review-verify",
    ):
        from .paired import Margins
        from .paired_certificate import audit_inputs, load_outcomes, summarize, verify, write_bundle

        try:
            if args.command == "order-weight":
                from .weight import inspect_weight

                result = inspect_weight(
                    args.panel,
                    args.policy,
                    args.sha256,
                    args.reverse,
                    args.session,
                    args.reply,
                    args.save,
                    args.check,
                    args.reuse,
                )
            elif args.command == "order-swap":
                from .swap import inspect_swap

                result = inspect_swap(
                    args.panel,
                    args.policy,
                    args.sha256,
                    args.reverse,
                    args.session,
                    args.reply,
                    args.save,
                    args.check,
                )
            elif args.command == "order-session" and args.ballots is not None:
                from .ballot_review import inspect_ballots

                if args.policy is not None or args.percent is not None or args.one_error:
                    raise ValueError("ballots uses its own one-error policy")
                result = inspect_ballots(
                    args.panel,
                    args.ballots,
                    args.sha256,
                    args.session,
                    args.decide,
                    args.save,
                    args.check,
                )
            elif args.command == "order-session" and args.one_error:
                from .one_error import inspect_one

                if args.policy is not None or args.percent is not None:
                    raise ValueError("one-error uses its own policy and a fixed fair design")
                result = inspect_one(
                    args.panel, args.sha256, args.session, args.decide, args.save, args.check
                )
            elif args.command == "order-session":
                from .adaptive_review import inspect_session

                result = inspect_session(
                    args.panel,
                    args.sha256,
                    args.session,
                    args.policy,
                    args.percent,
                    args.decide,
                    args.save,
                    args.check,
                )
            elif args.command == "order-errata":
                from .errata import inspect_errata

                result = inspect_errata(args.panel, args.sha256, args.check)
            elif args.command == "order-translations":
                from .translations import inspect_translations

                result = inspect_translations(
                    args.panel, args.common, args.local, args.sha256, args.check
                )
            elif args.command == "order-winner":
                from .winner import inspect_winner

                result = inspect_winner(
                    args.panel, args.corrections, args.sha256, args.release, args.audit, args.check
                )
            elif args.command == "order-gap":
                from .conditional_gap import inspect_gap

                result = inspect_gap(
                    args.panel,
                    args.sha256,
                    args.known,
                    args.min_gap,
                    args.factor,
                    args.release,
                    args.check,
                    args.private_coin,
                    args.prior_denominator,
                    args.whole_test,
                )
            elif args.command == "order-stop":
                from .stopping import inspect_stop

                result = inspect_stop(
                    args.panel,
                    args.sha256,
                    args.half,
                    args.release,
                    args.check,
                    args.pool,
                    args.max_gain,
                    args.also_uniform,
                    args.ties_only,
                )
            elif args.command == "order-plan":
                from .release_planner import inspect_plan

                result = inspect_plan(
                    args.tables, args.sha256, args.max_extra_milli, args.max_forced
                )
            elif args.command == "order-overlap":
                from .order_overlap import inspect_overlap

                result = inspect_overlap(args.views, args.sha256)
            elif args.command == "order-radius":
                from .key_radius import inspect_radius

                result = inspect_radius(args.panel, args.witness, args.top, args.sha256)
            elif args.command == "order-keys":
                from .key_sets import inspect_files

                result = inspect_files(args.panel, args.options, args.top, args.sha256)
            elif args.command == "order-repair":
                from .repair_order import repair

                result = repair(
                    args.scores, args.changes, args.updates, args.top, args.publish, args.sha256
                )
            elif args.command == "order-review":
                from .live_rank import review

                result = review(args.scores, args.reviewed, args.top, args.sha256)
            elif args.command == "order-share":
                from .order_proof import publish_order

                result = publish_order(
                    args.scores,
                    args.labels,
                    args.top,
                    args.policy,
                    args.folder,
                    args.proposal,
                    args.extra_plan,
                )
            elif args.command == "order-verify":
                from .order_proof import verify_order

                result = verify_order(args.scores, args.folder, args.sha256, args.audit)
            elif args.command == "link-stress":
                from .link_stress import stress_csv

                result = stress_csv(args.rows)
            elif args.command in ("link-bounds", "link-verify"):
                from .link_bounds import link_csv

                result = link_csv(args.rows, args.proof, checking=args.command == "link-verify")
            elif args.command in ("table-match", "table-verify"):
                from .table_match import compare_csv

                result = compare_csv(
                    args.left, args.right, args.proof, checking=args.command == "table-verify"
                )
            elif args.command == "class-audit":
                from .class_audit import audit_csv

                result = audit_csv(args.rows, args.classes)
            elif args.command == "review-rescore":
                from .rescore import review_csv

                result = review_csv(args.rows)
            elif args.command == "review-share":
                from .public_review import publish

                result = publish(
                    args.scores, args.labels, args.top, args.policy, args.folder, args.hide
                )
            elif args.command == "review-verify":
                from .public_review import verify_public

                result = verify_public(args.scores, args.folder, args.sha256, args.weights)
            elif args.command == "review-triage":
                from .review_minimum import triage as rank_reviews

                result = rank_reviews(args.scores)
            elif args.command == "review-minimum":
                from .review_minimum import review_minimum

                result = review_minimum(args.scores, args.pair, args.labels)
            elif args.command == "review-draw":
                from .review_draw import draw_review

                result = draw_review(
                    args.scores, args.budget, args.policy, args.folder, args.priority, args.method
                )
            elif args.command == "review-check":
                from .review_draw import check_review

                result = check_review(args.scores, args.folder, args.sha256)
            elif args.command == "key-bounds":
                from .key_bounds import key_audit

                result = key_audit(args.rows, args.alpha)
            elif args.command == "grade-audit":
                from .grading import read_grades
                from .paired import significance_level

                significance_level(args.alpha)
                grades = read_grades(args.rows)
                result = grades.summary()
                if args.pair:
                    result["comparison"] = grades.compare(*args.pair, alpha=args.alpha)
            elif args.command == "compare-bounds":
                counts = Margins(args.items, args.correct_a, args.correct_b)
                result = summarize(counts, args.alpha)
            elif args.command == "compare-missing":
                from .paired_certificate import read_partial

                result = read_partial(args.scores).analyze(args.alpha)
            elif args.command == "compare":
                codes = load_outcomes(args.scores, args.left, args.right)
                audits = audit_inputs(codes, args.left, args.right, args.reports)
                result = write_bundle(args.output_dir, codes, args.alpha, args.context, audits)
            else:
                from .paired_certificate import verify_linked_audits

                anchor = json.loads(args.anchor.read_text(encoding="utf-8"))
                result = verify(anchor, json.loads(args.witness.read_text(encoding="utf-8")))
                if args.audits:
                    verify_linked_audits(anchor, args.audits)
                    result["linked_audits_verified"] = True
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        except (OSError, ValueError, csv.Error) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1 if args.command == "verify-comparison" else 2
    if args.command == "ml-corpus-validate":
        try:
            dataset = load_ml_dataset(args.corpus, args.annotations, sources_root=args.sources_root)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"PASS: repositories={dataset.repository_count} blocks={dataset.block_count} "
            f"claims={dataset.claim_count} dataset_sha256={dataset.dataset_sha256}"
        )
        return 0
    if args.command == "ml-split":
        try:
            dataset = load_ml_dataset(args.corpus, args.annotations, sources_root=args.sources_root)
            split = build_owner_disjoint_split(
                list(dataset.repositories), list(dataset.blocks), seed=args.seed
            )
            leakage = cross_split_leakage(
                list(dataset.blocks), split, near_threshold=args.near_threshold
            )
            if leakage["status"] != "clear":
                raise ValueError(
                    f"cross-split leakage detected: exact={leakage['exact_pair_count']} "
                    f"near={leakage['near_pair_count']}"
                )
            payload = {**split, "dataset_sha256": dataset.dataset_sha256, "leakage": leakage}
            _write_new_json(args.output, payload)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"PASS: split_sha256={split['split_sha256']} output={args.output.resolve()}")
        return 0
    if args.command == "ml-train":
        try:
            rows = _load_json_list(args.rows, "ML training rows")
            if args.model == "sparse":
                model = train_sparse_logistic(
                    rows,
                    corpus_sha256=args.corpus_sha256,
                    split_sha256=args.split_sha256,
                    seed=args.seed,
                )
                write_sparse_logistic_model(model, args.output)
                digest = model.model_sha256
            else:
                manifest = train_transformer(
                    rows,
                    args.output,
                    corpus_sha256=args.corpus_sha256,
                    split_sha256=args.split_sha256,
                    config=TransformerConfig(seed=args.seed),
                )
                digest = str(manifest["manifest_sha256"])
        except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"PASS: model={args.model} model_sha256={digest} output={args.output.resolve()}")
        return 0
    if args.command == "ml-calibrate":
        try:
            result = calibrate_selective_thresholds(
                _load_json_list(args.records, "ML validation records"),
                corpus_sha256=args.corpus_sha256,
                split_sha256=args.split_sha256,
                model_sha256=args.model_sha256,
                minimum_decisions=args.minimum_decisions,
                minimum_owners=args.minimum_owners,
            )
            _write_new_json(args.output, result.to_dict())
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={result.status} coverage={result.candidate_coverage:.1%} "
            f"output={args.output.resolve()}"
        )
        return 0 if result.status == "calibrated" else 1
    if args.command == "ml-evaluate":
        try:
            calibration = _load_calibration(args.calibration)
            result = evaluate_frozen_selective(
                _load_json_list(args.records, "ML frozen evaluation records"),
                calibration,
                phase=args.phase,
                bootstrap_samples=args.bootstrap_samples,
            )
            _write_new_json(args.output, result)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={result['success_gate']['status']} precision={result['system']['precision']:.1%} "
            f"recall={result['system']['recall']:.1%} output={args.output.resolve()}"
        )
        return 0 if result["success_gate"]["status"] == "passed" else 1
    if args.command == "trial-register":
        try:
            registration = register_evidence_trial(
                protocol=args.protocol,
                evaluator=args.evaluator,
                acquisition=args.acquisition,
                source_config=args.source_config,
                analysis=args.analysis,
                exclusions=args.exclusions,
                output=args.output,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"status={registration['status']} output={args.output.resolve()}")
        return 0
    if args.command == "trial-verify-registration":
        errors = verify_evidence_trial_registration(
            args.registration,
            protocol=args.protocol,
            evaluator=args.evaluator,
            acquisition=args.acquisition,
            source_config=args.source_config,
            analysis=args.analysis,
            exclusions=args.exclusions,
        )
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        print("PASS: evidence trial registration matches every frozen artifact")
        return 0
    if args.command == "trial-validate-sample":
        try:
            result = validate_trial_sample(args.sample, args.protocol, exclusions=args.exclusions)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    if args.command == "trial-build-sample":
        try:
            result = build_trial_sample(args.candidates, args.enrollment, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"claims={len(result['claims'])} output={args.output.resolve()}")
        return 0
    if args.command == "trial-prepare-review":
        try:
            result = prepare_trial_review(args.sample, args.output_dir)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"reviewers_completed={result['reviewers_completed']} output={args.output_dir}")
        return 0
    if args.command == "trial-lock-gold":
        try:
            result = lock_trial_gold(args.review_dir, args.reviewer, args.adjudication, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"reviewers={result['reviewer_count']} output={args.output.resolve()}")
        return 0
    if args.command == "trial-score":
        try:
            arms = dict(args.arm)
            if len(arms) != len(args.arm):
                raise ValueError("trial arm names must be unique")
            result = score_evidence_trial(
                gold_path=args.gold,
                arm_paths=arms,
                protocol_path=args.protocol,
                registration_path=args.registration,
                output=args.output,
                bootstrap_samples=args.bootstrap_samples,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"h1={result['primary_analysis']['h1_status']} output={args.output.resolve()}")
        return 0
    if args.command == "keygen":
        from .signing import generate_keypair, password_from_environment

        try:
            fingerprint = generate_keypair(
                args.private_key,
                args.public_key,
                password_from_environment(args.password_env),
            )
        except (OSError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"private_key={args.private_key.resolve()}")
        print(f"public_key={args.public_key.resolve()}")
        print(f"public_key_fingerprint_sha256={fingerprint}")
        return 0
    if args.command == "sign":
        from .signing import password_from_environment, sign_certificate

        output = args.output or args.certificate.with_name(f"{args.certificate.name}.sig.json")
        try:
            payload = sign_certificate(
                args.certificate,
                args.private_key,
                output,
                password_from_environment(args.password_env),
            )
        except (OSError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"signature={output.resolve()}")
        print(f"public_key_fingerprint_sha256={payload['public_key']['fingerprint_sha256']}")
        return 0
    if args.command == "verify-signature":
        from .signing import verify_certificate_signature

        errors = verify_certificate_signature(
            args.certificate,
            args.signature,
            args.public_key,
            args.artifact_dir,
        )
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        print("PASS: Ed25519 signature is valid and matches the trusted public key")
        return 0
    if args.command == "serve":
        import uvicorn

        if not _loopback_host(args.host) and not args.allow_network:
            print(
                "ERROR: refusing a non-loopback bind without --allow-network; "
                "ReproCheck has no authentication, TLS, or multi-user isolation",
                file=sys.stderr,
            )
            return 2
        if not _loopback_host(args.host):
            print(
                "WARNING: network mode exposes an unauthenticated local research tool; "
                "use only on a trusted isolated network",
                file=sys.stderr,
            )
        uvicorn.run("reprocheck.web:app", host=args.host, port=args.port, reload=False)
        return 0
    if args.command == "verify":
        errors = verify_certificate_file(args.certificate, args.artifact_dir)
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        print("PASS: certificate schema, checksum, and supplied artifacts match")
        return 0
    if args.command == "graph":
        errors = verify_certificate_file(args.certificate)
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        try:
            payload = json.loads(args.certificate.read_text(encoding="utf-8"))
            graph_payload = payload.get("evidence_graph")
            if not isinstance(graph_payload, dict):
                raise ValueError("certificate does not contain an evidence graph")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        args.output.parent.mkdir(parents=True, exist_ok=True)
        content = (
            render_mermaid(graph_payload)
            if args.format == "mermaid"
            else json.dumps(graph_payload, ensure_ascii=False, indent=2) + "\n"
        )
        args.output.write_text(content, encoding="utf-8")
        print(
            f"nodes={len(graph_payload['nodes'])} edges={len(graph_payload['edges'])} "
            f"output={args.output.resolve()}"
        )
        return 0
    if args.command == "witness":
        try:
            payload = build_witness_file(
                args.certificate,
                args.finding_index,
                args.output,
                args.artifact_dir,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"nodes={len(payload['nodes'])} edges={len(payload['edges'])} "
            f"candidates={payload['minimality']['candidate_groundings_checked']} "
            f"output={args.output.resolve()}"
        )
        return 0
    if args.command == "verify-witness":
        errors = verify_witness_file(args.witness, args.certificate, args.artifact_dir)
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        print("PASS: witness is source-grounded, canonical, and minimal under its verifier rule")
        return 0
    if args.command == "witness-benchmark":
        try:
            result = run_witness_benchmark(args.output, repeats=args.repeats)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        summary = result["summary"]
        print(
            f"cases={summary['case_count']} node_reduction={summary['node_reduction']:.1%} "
            f"byte_reduction={summary['serialized_byte_reduction']:.1%} "
            f"tamper_rejection={summary['tamper_rejection_rate']:.1%} "
            f"output={args.output.resolve()}"
        )
        return 0 if witness_benchmark_passed(result) else 1
    if args.command == "witness-source-benchmark":
        try:
            result = run_witness_source_benchmark(args.protocol, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        summary = result["summary"]
        print(
            f"cases={summary['case_count']} mutations={summary['controlled_mutation_cases']} "
            f"controls={summary['negative_control_cases']} natural={summary['natural_cases']} "
            f"verification={summary['independent_verification_rate']:.1%} "
            f"tamper_rejection={summary['tamper_rejection_rate']:.1%} "
            f"output={args.output.resolve()}"
        )
        return 0 if witness_source_benchmark_passed(result) else 1
    if args.command == "holdout-register":
        try:
            registration = register_external_holdout(args.protocol, args.evaluator, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={registration['status']} sources={registration['source_pool_count']} "
            f"external_reviewers_completed=0 output={args.output.resolve()}"
        )
        return 0
    if args.command == "holdout-verify-registration":
        errors = verify_external_holdout_registration(
            args.registration, args.protocol, args.evaluator
        )
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        print("PASS: external holdout protocol and evaluator match the immutable registration")
        return 0
    if args.command == "human-study-prepare":
        try:
            manifest = prepare_human_study_master(args.protocol, args.output_dir)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={manifest['status']} cases={manifest['case_count']} "
            f"participants_completed=0 output={args.output_dir.resolve()}"
        )
        return 0
    if args.command == "human-study-verify":
        verifier = (
            verify_human_study_public_lock if args.public_lock_only else verify_human_study_master
        )
        errors = verifier(args.master_dir, args.protocol)
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
            return 1
        if args.public_lock_only:
            print("PASS: public human-study commitment and protocol are immutable and unexecuted")
        else:
            print("PASS: human-study master is immutable, unexecuted, and internally consistent")
        return 0
    if args.command == "human-study-issue":
        try:
            packet = issue_human_study_packet(
                args.master_dir,
                args.participant_code,
                args.approval_reference,
                args.output_dir,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"participant={packet['participant_code']} arm={packet['counterbalance_arm']} "
            f"cases={len(packet['assignments'])} output={args.output_dir.resolve()}"
        )
        return 0
    if args.command == "human-study-score":
        try:
            result = score_human_study(args.master_dir, args.response, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={result['status']} participants={result['participant_count']} "
            f"output={args.output.resolve()}"
        )
        return 0
    if args.command == "benchmark":
        result = run_controlled_benchmark(args.output)
        print(
            f"cases={len(result['cases'])} pass_rate={result['case_pass_rate']:.1%} "
            f"finding_recall={result['expected_finding_recall']:.1%} "
            f"finding_precision={result['expected_finding_precision']:.1%} "
            f"input_rejection={result['invalid_input_rejection_rate']:.1%} "
            f"tamper_detection={result['certificate_tamper_detection_rate']:.1%} "
            f"unexpected={result['unexpected_findings']}"
        )
        print(f"output={args.output.resolve()}")
        passed = (
            result["case_pass_rate"] == 1.0
            and result["expected_finding_recall"] == 1.0
            and result["expected_finding_precision"] == 1.0
            and result["invalid_input_rejection_rate"] == 1.0
            and result["certificate_integrity_rate"] == 1.0
            and result["certificate_tamper_detection_rate"] == 1.0
            and result["unexpected_findings"] == 0
        )
        return 0 if passed else 1
    if args.command == "ablation":
        result = run_evidence_ablation(args.output)
        summaries = result["systems"]
        print(
            f"cases={result['case_counts']['total']} "
            f"defects={result['case_counts']['defects']} "
            f"controls={result['case_counts']['negative_controls']}"
        )
        for system in result["design"]["systems_in_order"]:
            summary = summaries[system]
            print(
                f"{system}: sensitivity={summary['sensitivity']:.1%} "
                f"specificity={summary['specificity']:.1%} "
                f"balanced_accuracy={summary['balanced_accuracy']:.1%} "
                f"family_coverage={summary['family_coverage_rate']:.1%}"
            )
        print(f"output={args.output.resolve()}")
        return 0 if ablation_passed(result) else 1
    if args.command == "review-prepare":
        try:
            manifest = prepare_external_review(
                args.corpus,
                args.output_dir,
                sample_artifacts=args.sample_artifacts,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"sample_artifacts={args.sample_artifacts} "
            f"external_reviews_completed={manifest['external_reviews_completed']} "
            f"output={args.output_dir.resolve()}"
        )
        print(
            "Send only public/; private/PRIVATE-gold.json must remain hidden until responses freeze"
        )
        return 0
    if args.command == "review-score":
        try:
            result = score_external_review(args.gold, args.reviewer, args.output)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"reviewers={result['reviewer_count']} "
            f"exact_agreement={result['inter_reviewer']['exact_artifact_agreement']:.1%} "
            f"adjudication_required={str(result['adjudication_required']).lower()} "
            f"output={args.output.resolve()}"
        )
        return 1 if result["adjudication_required"] else 0
    if args.command == "study":
        try:
            result = run_real_artifact_study(
                args.corpus,
                args.output,
                repeats=args.repeats,
                bootstrap_samples=args.bootstrap_samples,
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"artifacts={result['corpus']['artifacts']} "
            f"claims={result['corpus']['annotated_claims']} "
            f"precision={result['reprocheck']['precision']:.1%} "
            f"recall={result['reprocheck']['recall']:.1%} "
            f"baseline_recall={result['naive_inline_baseline']['recall']:.1%} "
            f"format_baseline_recall={result['format_aware_baseline']['recall']:.1%} "
            f"defect_detection="
            f"{result['mutation_detection']['reprocheck']['defect_detection_rate']:.1%} "
            f"controls={result['mutation_detection']['reprocheck']['negative_control_correct_rate']:.1%}"
        )
        passed = study_passed(result)
        print(f"research_criteria={'met' if passed else 'unmet'}")
        print(f"output={args.output.resolve()}")
        return 0 if passed or args.report_only else 1
    if args.command == "check":
        try:
            result = run_project_check(args.manifest, args.output_dir, html=args.html)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(
            f"status={result['status']} experiments={len(result['experiments'])} "
            f"output={(args.output_dir / 'batch-certificate.json').resolve()}"
        )
        for experiment in result["experiments"]:
            print(
                f"{experiment['id']}: status={experiment['status']} "
                f"findings={experiment['findings']} certificate={experiment['certificate']}"
            )
        return 1 if result["status"] == "needs_review" else 0
    if args.command == "demo":
        root = Path(__file__).parent / "demo_data"
        args.output_dir.mkdir(parents=True, exist_ok=True)
        report = run_audit(
            report_path=root / "report.md",
            predictions_path=root / "predictions.csv",
            train_path=root / "train.csv",
            test_path=root / "test.csv",
            label_column="label",
            group_column="source_id",
            identity_columns=["text"],
        )
        json_path = args.output_dir / "demo-audit.json"
        html_path = args.output_dir / "demo-audit.html"
        _write_outputs(report, json_path, html_path)
        print(f"status={report.status} findings={len(report.findings)}")
        print(f"json={json_path.resolve()}")
        print(f"html={html_path.resolve()}")
        return 0

    identity_columns = (
        [value.strip() for value in args.identity_columns.split(",") if value.strip()]
        if args.identity_columns
        else None
    )
    try:
        metric_tolerances = dict(args.metric_tolerance)
        if len(metric_tolerances) != len(args.metric_tolerance):
            raise ValueError("Duplicate --metric-tolerance option")
        report = run_audit(
            report_path=args.report,
            report_selector=args.report_selector,
            notebook_path=args.notebook,
            metrics_path=args.metrics,
            metrics_selector=args.metrics_selector,
            detections_path=args.detections,
            predictions_path=args.predictions,
            train_path=args.train,
            test_path=args.test,
            label_column=args.label_column,
            group_column=args.group_column,
            identity_columns=identity_columns,
            text_column=args.text_column,
            near_threshold=args.near_threshold,
            near_method=args.near_method,
            positive_label=args.positive_label,
            average=args.average,
            prediction_task=args.prediction_task,
            tolerance=args.tolerance,
            metric_tolerances=metric_tolerances,
            extra_artifacts=args.artifact,
        )
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    _write_outputs(report, args.output, args.html)
    print(f"status={report.status} findings={len(report.findings)} output={args.output}")
    return 1 if report.status == "needs_review" else 0


def _write_outputs(report, json_path: Path, html_path: Path | None) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if html_path:
        html_path.parent.mkdir(parents=True, exist_ok=True)
        render_html(report, html_path)


def _load_json_list(path: Path, label: str) -> list[dict[str, object]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot load {label}: {path}") from error
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError(f"{label} must be a JSON array of objects")
    return payload


def _write_new_json(path: Path, payload: object) -> None:
    if path.exists():
        raise ValueError(f"output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_contract_json(payload) + "\n", encoding="utf-8")


def _load_calibration(path: Path) -> CalibrationResult:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot load ML calibration: {path}") from error
    if not isinstance(payload, dict) or set(payload) != set(CalibrationResult.__dataclass_fields__):
        raise ValueError("ML calibration has unexpected or missing fields")
    thresholds = payload.get("thresholds")
    if not isinstance(thresholds, dict) or set(thresholds) != set(
        SelectiveThresholds.__dataclass_fields__
    ):
        raise ValueError("ML calibration thresholds have unexpected or missing fields")
    return CalibrationResult(**{**payload, "thresholds": SelectiveThresholds(**thresholds)})


def _metric_tolerance_spec(value: str) -> tuple[str, float]:
    metric, separator, threshold = value.partition("=")
    if separator and metric.strip():
        try:
            return metric.strip(), float(threshold)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError("Expected METRIC=VALUE")


def _artifact_spec(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("artifact must use ROLE=PATH")
    role, raw_path = (part.strip() for part in value.split("=", 1))
    if not role or not raw_path:
        raise argparse.ArgumentTypeError("artifact must use non-empty ROLE=PATH")
    return role, Path(raw_path)


def _named_path(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("value must use NAME=PATH")
    name, raw_path = (part.strip() for part in value.split("=", 1))
    if not name or not raw_path:
        raise argparse.ArgumentTypeError("value must use non-empty NAME=PATH")
    return name, Path(raw_path)


def _loopback_host(host: str) -> bool:
    if host.strip().casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
