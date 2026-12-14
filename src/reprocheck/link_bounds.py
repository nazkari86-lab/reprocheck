"""Sharp score differences when only the linkage block of a label is known."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

FORMAT = "reprocheck.link-bounds.v1"
Item = tuple[int, int, frozenset[int]]
Block = list[Item]


def _number(raw: str) -> int:
    if not (raw.isascii() and raw.isdecimal() and len(raw) <= 10 and int(raw) < 2**31):
        raise ValueError("expected a nonnegative decimal code below 2^31")
    return int(raw)


def _read(path: Path) -> tuple[list[Block], str]:
    with path.open("rb") as f:
        buf = f.read(16_000_001)
    if len(buf) > 16_000_000:
        raise ValueError("CSV over 16 MB")
    rows = csv.reader(io.StringIO(buf.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, []) != ["block", "a", "b", "accepted"]:
        raise ValueError("expected header block,a,b,accepted")
    blocks: dict[str, Block] = {}
    retained = 0
    for i, row in enumerate(rows):
        if i >= 50000 or len(row) != 4:
            raise ValueError("expected up to 50000 four-field rows")
        group, a, b, labels = row
        if not group or group.strip() != group:
            raise ValueError("invalid block identifier")
        items = blocks.setdefault(group, [])
        if len(items) >= 128:
            raise ValueError("at most 128 rows per block")
        raw = [] if labels == "-" else labels.split("|")
        accepted = frozenset(map(_number, raw))
        if len(accepted) != len(raw):
            raise ValueError("repeated label within a set")
        retained += bool(accepted)
        items.append((_number(a), _number(b), accepted))
    if not retained:
        raise ValueError("at least one nonempty label set is required")
    return list(blocks.values()), hashlib.sha256(buf).hexdigest()


def _rectangular(cost: list[list[int]], n: int):
    """Integer Hungarian shortest augmenting paths. Every exception needs a slot."""
    k = len(cost)
    u, v = [0] * (k + 1), [0] * (n + 1)
    owner, prev = [0] * (n + 1), [0] * (n + 1)
    for target in range(1, k + 1):
        owner[0] = target
        slot = 0
        seen = [False] * (n + 1)
        slack = [10**9] * (n + 1)
        while owner[slot]:
            seen[slot] = True
            target_id = owner[slot]
            row = cost[target_id - 1]
            step, nxt = 10**9, 0
            for i in range(1, n + 1):
                if seen[i]:
                    continue
                candidate = row[i - 1] - u[target_id] - v[i]
                if candidate < slack[i]:
                    slack[i], prev[i] = candidate, slot
                if slack[i] < step or (slack[i] == step and not owner[i]):
                    step, nxt = slack[i], i
            for i in range(n + 1):
                if seen[i]:
                    u[owner[i]] += step
                    v[i] -= step
                else:
                    slack[i] -= step
            slot = nxt
        while slot:
            owner[slot] = owner[prev[slot]]
            slot = prev[slot]
    return owner[1:], u[1:], v[1:]


def endpoint(block: Block, sign: int) -> dict:
    """Lift a rectangular solution to a full assignment and dual potentials."""
    n = len(block)
    columns = [
        tuple(sign * ((a in labels) - (b in labels)) for a, b, _ in block) for _, _, labels in block
    ]
    common = Counter(columns).most_common(1)[0][0]
    exceptional = [j for j, col in enumerate(columns) if col != common]
    cost = [[w - base for w, base in zip(columns[j], common)] for j in exceptional]
    owner, u, v = _rectangular(cost, n)
    spare = iter(j for j, col in enumerate(columns) if col == common)
    mapping = [exceptional[p - 1] if p else next(spare) for p in owner]
    prices = [0] * n
    for t, j in enumerate(exceptional):
        prices[j] = u[t]
    return {"map": mapping, "row": [x + y for x, y in zip(common, v)], "label": prices}


def check(block: Block, witness: object, sign: int) -> int:
    """No optimizer call. Each feasible dual bounds all assignments of this block."""
    n = len(block)
    if not isinstance(witness, dict) or set(witness) != {"map", "row", "label"}:
        raise ValueError("invalid bound certificate")
    for items in witness.values():
        if not isinstance(items, list) or len(items) != n or any(type(x) is not int for x in items):
            raise ValueError("expected integer vectors of block length")
    rows, labels, assignment = witness["row"], witness["label"], witness["map"]
    if sorted(assignment) != list(range(n)):
        raise ValueError("not a permutation inside the block")
    value = 0
    for i, (a, b, _) in enumerate(block):
        for j, (_, _, accepted) in enumerate(block):
            cost = sign * ((a in accepted) - (b in accepted))
            if rows[i] + labels[j] > cost:
                raise ValueError("infeasible dual bound")
            if assignment[i] == j:
                value += cost
    if value != sum(rows) + sum(labels):
        raise ValueError("matching does not attain the bound")
    return sign * value


def verdict(lo: int, hi: int) -> str:
    if lo > 0:
        return "a_always_ahead"
    if hi < 0:
        return "b_always_ahead"
    if lo < 0 < hi:
        return "both_leads_possible"
    if lo == hi:
        return "always_tied"
    return "a_or_tie" if lo == 0 else "b_or_tie"


def link_csv(path: Path, proof: Path, *, checking: bool) -> dict:
    blocks, digest = _read(path)
    meta = {"format": FORMAT, "sha256": digest}
    if checking:
        with proof.open("rb") as f:
            blob = f.read(32_000_001)
        if len(blob) > 32_000_000:
            raise ValueError("proof over 32 MB")
        try:
            data = json.loads(blob)
        except RecursionError as exc:
            raise ValueError("invalid nested proof") from exc
        if (
            not isinstance(data, dict)
            or set(data) != {*meta, "bounds"}
            or any(data[k] != v for k, v in meta.items())
        ):
            raise ValueError("wrong proof schema or CSV hash")
        bounds = data["bounds"]
        if not isinstance(bounds, list) or len(bounds) != len(blocks):
            raise ValueError("wrong block count")
    else:
        bounds = [[endpoint(block, side) for side in (1, -1)] for block in blocks]
    lower = upper = nominal = retained = 0
    for block, pair in zip(blocks, bounds):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("expected two endpoint proofs")
        lower += check(block, pair[0], 1)
        upper += check(block, pair[1], -1)
        for a, b, accepted in block:
            nominal += (a in accepted) - (b in accepted)
            retained += bool(accepted)
    if not checking:
        with proof.open("x", encoding="utf-8") as f:
            json.dump({**meta, "bounds": bounds}, f, separators=(",", ":"))
            f.write("\n")
    return {
        **meta,
        "status": "verified" if checking else "certified",
        "blocks": len(blocks),
        "rows": sum(map(len, blocks)),
        "retained": retained,
        "nominal_gap": nominal,
        "min_gap": lower,
        "max_gap": upper,
        "order": verdict(lower, upper),
        "scope": "Hit count A minus B under a shared bijection within each block. "
        "Empty label sets are excluded. Intermediate integers may be unattainable.",
    }
