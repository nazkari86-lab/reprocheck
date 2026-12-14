"""Issue and verify one whole-batch exclusion proof for an ordered model list."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from ._openings import _authenticate, _commit_sets, _hex
from .batch_order import Cover, Panel, assertions, build, cheapest, greedy, public_caps, reduce_set
from .public_review import encode, indices, read_object, require
from .review_draw import _digest
from .review_minimum import _labels

FORMAT = "reprocheck.batch-order.v1"
FIELDS = {"format", "scores_sha256", "policy", "counts", "ranking", "top", "root"}


def scores(path: Path):
    buf = path.read_bytes()
    rows = csv.reader(io.StringIO(buf.decode("utf-8-sig"), newline=""), strict=True)
    head = next(rows, [])
    names = head[2:]
    require(
        head[:2] == ["item_id", "batch"]
        and 2 <= len(names) <= 64
        and len(set(head)) == len(head)
        and all(s and s == s.strip() for s in names),
        "expected item_id,batch and 2 to 64 systems",
    )
    ids: dict[str, None] = {}
    groups: dict[str, int] = {}
    columns = [0] * len(names)
    for i, row in enumerate(rows):
        require(
            i < 10000
            and len(row) == len(head)
            and row[0] not in ids
            and all(v and v.strip() == v for v in row[:2])
            and all(v in ("0", "1") for v in row[2:]),
            "expected unique IDs, batch and binary scores, up to 10000 rows",
        )
        ids[row[0]] = None
        groups[row[1]] = groups.get(row[1], 0) | (1 << i)
        for j, s in enumerate(row[2:]):
            if s == "1":
                columns[j] |= 1 << i
    require(0 < len(groups) <= 256, "expected 1 to 256 batches")
    keys = sorted(groups)
    return list(ids), names, keys, [groups[k] for k in keys], columns, _digest(buf)


def _read(path: Path, fields: set[str]) -> dict[str, Any]:
    try:
        return read_object(path.read_bytes(), fields)
    except RecursionError as e:
        raise ValueError("nested input") from e


def _selection(raw: object, n: int) -> set[int]:
    require(
        isinstance(raw, list)
        and all(type(i) is int and 0 <= i < n for i in raw)
        and raw == sorted(set(raw)),
        "invalid batch list",
    )
    return set(raw)  # type: ignore[arg-type]


def lower_bounds(view: Cover, weights: list) -> tuple[int, int, int]:
    """Only counts, opened flags and nonnegative integer price hints are used."""
    prices = view.panel.prices
    simple = 0
    for j, d in enumerate(view.demand):
        if d:
            upper = [
                g if b in view.opened else view.widths[j][b] for b, g in enumerate(view.gain[j])
            ]
            simple = max(simple, cheapest(upper, prices, d)[0])
    joint = loose = simple
    require(isinstance(weights, list) and len(weights) <= 12, "expected up to 12 price vectors")
    for w in weights:
        target, coupled, relaxed = public_caps(view, w)
        joint = max(joint, cheapest(coupled, prices, target)[0])
        loose = max(loose, cheapest(relaxed, prices, target)[0])
    return simple, loose, joint


def publish_order(
    score_path: Path,
    labels: Path,
    k: int,
    policy: str,
    folder: Path,
    proposal: Path | None = None,
    extra_plan: Path | None = None,
) -> dict:
    ids, names, _, masks, cols, digest = scores(score_path)
    flags = _labels(ids, labels.read_bytes())
    require(len(flags) == len(ids) and all(flags.values()), "missing flags")
    require(bool(policy.strip()), "empty policy")
    codes = bytes(int(flags[name]) for name in ids)
    removed = sum(1 << i for i, v in enumerate(codes) if v)
    panel = Panel(cols, masks, [(bits & removed).bit_count() for bits in masks])
    require(sum(codes) < len(ids), "all rows dropped")
    groups = panel.ranking(removed, k)
    claims = assertions(groups, len(names), k)
    full = build(panel, claims, removed, set(range(len(masks))))
    if proposal is None:
        chosen = reduce_set(full, greedy(full))
        weights = [[int(d > 0) for d in full.demand]] if any(full.demand) else []
    else:
        info = _read(proposal, {"open", "weights"})
        chosen = _selection(info["open"], len(masks))
        weights = info["weights"]
    require(full.valid(chosen), "proposal cannot prove order")
    require(isinstance(weights, list) and len(weights) <= 12, "invalid prices")
    for row in weights:
        public_caps(full, row)
    targets = [set(indices(sum(masks[b] for b in chosen)))]
    extra, audit_weights = set(), []
    if extra_plan:
        audit = _read(extra_plan, {"extra", "weights"})
        extra = _selection(audit["extra"], len(masks))
        require(bool(extra) and extra.isdisjoint(chosen), "expected additional unopened batches")
        audit_weights = audit["weights"]
        require(isinstance(audit_weights, list) and len(audit_weights) <= 12, "invalid prices")
        for w in audit_weights:
            public_caps(full, w)
        targets.append(set(indices(sum(masks[b] for b in extra))))
    openings = _commit_sets(codes, targets)
    root, opened, frontier = openings[0]
    anchor = {
        "format": FORMAT,
        "scores_sha256": digest,
        "policy": policy,
        "counts": panel.counts,
        "ranking": groups,
        "top": k,
        "root": root,
    }
    proof = {"open": sorted(chosen), "rows": opened, "frontier": frontier, "weights": weights}
    pin = _digest(encode(anchor))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "anchor.json").write_bytes(encode(anchor))
    (folder / "proof.json").write_bytes(encode(proof))
    if extra_plan:
        other, rows, rest = openings[1]
        require(other == root, "inconsistent opening roots")
        (folder / "audit.json").write_bytes(
            encode(
                {"open": sorted(extra), "rows": rows, "frontier": rest, "weights": audit_weights}
            )
        )
    return verify_order(score_path, folder, pin, bool(extra_plan))


def _opening(proof: dict, n: int, root: str, panel: Panel) -> tuple[set[int], int]:
    chosen = _selection(proof["open"], len(panel.batches))
    rows = proof["rows"]
    require(isinstance(rows, list) and isinstance(proof["frontier"], list), "invalid openings")
    _authenticate(n, root, rows, proof["frontier"])
    require(all(r[1] in (0, 1) for r in rows), "nonbinary flag")
    opened = sum(1 << i for i, _, _ in rows)
    require(opened == sum(panel.batches[b] for b in chosen), "must open complete batches")
    removed = sum(1 << i for i, x, _ in rows if x)
    require(
        all((removed & panel.batches[b]).bit_count() == panel.counts[b] for b in chosen),
        "wrong opened count",
    )
    return chosen, removed


def verify_order(score_path: Path, folder: Path, pin: str, audit: bool = False) -> dict:
    ids, names, keys, masks, cols, digest = scores(score_path)
    anchor = _read(folder / "anchor.json", FIELDS)
    require(
        _digest(encode(anchor)) == pin
        and anchor["format"] == FORMAT
        and digest == anchor["scores_sha256"],
        "wrong anchor or score file",
    )
    require(isinstance(anchor["policy"], str) and bool(anchor["policy"].strip()), "invalid policy")
    _hex(anchor["root"], 32)
    proof = _read(folder / "proof.json", {"open", "rows", "frontier", "weights"})
    k = anchor["top"]
    groups = anchor["ranking"]
    claims = assertions(groups, len(names), k)
    ns = anchor["counts"]
    require(
        isinstance(ns, list)
        and len(ns) == len(masks)
        and all(type(x) is int and 0 <= x <= bits.bit_count() for x, bits in zip(ns, masks))
        and sum(ns) < len(ids),
        "invalid counts",
    )
    panel = Panel(cols, masks, ns)
    chosen, removed = _opening(proof, len(ids), anchor["root"], panel)
    view = build(panel, claims, removed, chosen)
    require(view.valid(chosen), "insufficient evidence")
    single, loose, joint = lower_bounds(view, proof["weights"])
    cost = view.cost(chosen)
    extra = set()
    initial = joint
    if audit:
        other = _read(folder / "audit.json", {"open", "rows", "frontier", "weights"})
        extra, flags = _opening(other, len(ids), anchor["root"], panel)
        require(bool(extra) and extra.isdisjoint(chosen), "invalid audit supplement")
        expanded = build(panel, claims, removed | flags, chosen | extra)
        x, y, z = lower_bounds(expanded, other["weights"])
        single, loose, joint = max(x, single), max(y, loose), max(z, joint)
    require(single <= loose <= joint <= cost, "inconsistent proof prices")
    return {
        "status": "verified",
        "anchor_sha256": pin,
        "policy": anchor["policy"],
        "top": k,
        "ranking": [[names[j] for j in g] for g in groups],
        "retained": len(ids) - sum(ns),
        "batches": len(masks),
        "opened": [keys[b] for b in sorted(chosen)],
        "cost": cost,
        "audit_rows": view.cost(extra),
        "initial_lower": initial,
        "total_rows": cost + view.cost(extra),
        "single_lower": single,
        "separate_lower": loose,
        "shared_lower": joint,
        "unresolved": cost - joint,
        "minimum_certified": joint == cost,
        "claims": [
            {
                "a": names[a],
                "b": names[b],
                "threshold": threshold,
                "before": view.lower[i],
                "guaranteed": guaranteed,
            }
            for i, ((a, b, threshold), guaranteed) in enumerate(
                zip(claims, view.guaranteed(chosen))
            )
        ],
        "scope": "Given trusted batch counts and the pinned inputs. Charges all rows in each opened batch. "
        "Bounds concern retrospective proofs of this prefix, including cutoff ties.",
    }
