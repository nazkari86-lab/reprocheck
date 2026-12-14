"""Selective disclosure for a fixed family of individual exclusion tests.

The verifier and its lower bound use only scores and authenticated open rows.
A commitment carries no extra counting information in the proof model.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from ._openings import _authenticate, _commit, _hex
from .review_draw import _digest, _matrix
from .review_minimum import _labels
from .review_risk import mask

SCHEMA = "reprocheck.public-review.v1"
PRICE = "reprocheck.review-bound.v1"
WEIGHTS = ((1, 0), (0, 1), (1, 1), (20, 21), (21, 20), (2, 3), (3, 2))


def require(condition: bool, why: str) -> None:
    if not condition:
        raise ValueError(why)


def _distinct(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def read_object(blob: bytes, fields: set[str]) -> dict[str, Any]:
    data = json.loads(blob.decode("utf-8"), object_pairs_hook=_distinct)
    require(isinstance(data, dict) and set(data) == fields, "unexpected proof fields")
    return data


def encode(payload: dict[str, Any]) -> bytes:
    return (
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def indices(bits: int) -> Iterator[int]:
    while bits:
        bit = bits & -bits
        yield bit.bit_length() - 1
        bits ^= bit


@lru_cache(maxsize=3)
def critical_counts(n: int) -> tuple[int, ...]:
    # Pascal recurrence from benchmarks/certificate_cost/verify_offline.py.
    # critical[m] is the last significant minority count at m discordances.
    critical = [-1] * 6 + [0]
    k = 0
    mass = tail = 1
    for m in range(7, n + 1):
        tail = 2 * tail - mass
        mass = mass * m // (m - k)
        nxt = mass * (m - k) // (k + 1)
        if 40 * (tail + nxt) <= 1 << m:
            tail += nxt
            mass = nxt
            k += 1
        critical.append(k)
    return tuple(critical[: n + 1])


@lru_cache(maxsize=3)
def thresholds(n: int) -> tuple[list[int], list[int]]:
    critical = critical_counts(n)
    need, block = [], []
    x = y = 0
    for other in range(n + 1):
        while other + x <= n and (x <= other or other > critical[x + other]):
            x += 1
        need.append(x if other + x <= n else n + 1)
        while other + y <= n and other > y and y <= critical[other + y]:
            y += 1
        block.append(y if other + y <= n else n + 1)
    return need, block


@dataclass(frozen=True)
class Panel:
    ids: list[str]
    names: list[str]
    pairs: list[tuple[int, int]]
    sides: list[tuple[int, int]]
    digest: str

    @classmethod
    def load(cls, raw: bytes, top: int) -> Panel:
        ids, names, table = _matrix(raw)
        n = len(ids)
        require(n > 0 and type(top) is int and 1 <= top <= len(table.pairs), "invalid family size")
        need, block = thresholds(n)

        def radius(i: int) -> int:
            a, b = sorted((s.bit_count() for s in table.sides[i]), reverse=True)
            if a >= need[b]:
                return a - need[b] + 1
            return b - block[a] + 1 if block[a] else n + 1

        order = sorted(range(len(table.pairs)), key=radius)[:top]
        return cls(
            ids,
            names,
            [table.pairs[i] for i in order],
            [table.sides[i] for i in order],
            _digest(raw),
        )


@dataclass(frozen=True)
class Demand:
    keep: int
    drop: int
    # Each entry (x,y) is the minimum required retentions at y exclusions.
    options: list[tuple[int, int]]

    def cost(self, c: int, d: int) -> int:
        return min(c * x + d * y for x, y in self.options)


@dataclass
class Public:
    panel: Panel
    kept: int
    dropped: int
    signs: list[int]
    policy: str

    @classmethod
    def check(cls, panel: Panel, kept: int, dropped: int, policy: str) -> Public:
        size = len(panel.ids)
        require(
            min(kept, dropped) >= 0
            and (kept | dropped).bit_length() <= size
            and not kept & dropped,
            "bad review masks",
        )
        need, _ = thresholds(size)
        signs = []
        for left, right in panel.sides:
            x, y = (left & kept).bit_count(), (right & kept).bit_count()
            a, b = (left & ~dropped).bit_count(), (right & ~dropped).bit_count()
            if x >= need[b]:
                signs.append(1)
            elif y >= need[a]:
                signs.append(-1)
            elif a < need[y] and b < need[x]:
                signs.append(0)
            else:
                raise ValueError("insufficient openings for the selected family")
        return cls(panel, kept, dropped, signs, policy)

    @property
    def size(self) -> int:
        return (self.kept | self.dropped).bit_count()

    def demands(self) -> Iterator[tuple[int, int, Demand]]:
        need, block = thresholds(len(self.panel.ids))
        for rank, ((left, right), sign) in enumerate(
            zip(self.panel.sides, self.signs, strict=True)
        ):
            for side, (wins, losses) in enumerate(((left, right), (right, left))):
                if sign and (sign > 0) != (side == 0):
                    continue
                # Unknown rows may support either outcome in a competing proof.
                keep, drop = wins & ~self.dropped, losses & ~self.kept
                counts = need if sign else block
                a, b = keep.bit_count(), losses.bit_count()
                options = [
                    (counts[b - v], v) for v in range(drop.bit_count() + 1) if counts[b - v] <= a
                ]
                require(bool(options), "incompatible count limits")
                yield rank, side, Demand(keep, drop, options)

    def bounds(self, terms: list[Any]) -> tuple[int, int]:
        """Best single-pair bound and public weighted bound. No floating point."""
        require(isinstance(terms, list), "invalid weights")
        prices: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
        seen = set()
        for term in terms:
            require(
                isinstance(term, list)
                and len(term) == 5
                and all(type(z) is int and 0 <= z <= 10**15 for z in term),
                "invalid price",
            )
            rank, side, c, d, w = term
            key = (rank, side, c, d)
            require((c, d) in WEIGHTS and w > 0 and key not in seen, "invalid or duplicate term")
            seen.add(key)
            prices.setdefault((rank, side), []).append((c, d, w))
        gain_keep = [0] * len(self.panel.ids)
        gain_drop = [0] * len(self.panel.ids)
        floors = [0] * len(self.signs)
        target = 0
        for rank, side, dem in self.demands():
            floors[rank] += dem.cost(1, 1)
            first = second = 0
            for c, d, w in prices.pop((rank, side), []):
                target += w * dem.cost(c, d)
                first += c * w
                second += d * w
            if first:
                for i in indices(dem.keep):
                    gain_keep[i] += first
            if second:
                for i in indices(dem.drop):
                    gain_drop[i] += second
        require(not prices, "term targets an absent constraint")
        single = max(floors)
        prices_sorted = sorted(map(max, gain_keep, gain_drop), reverse=True)
        used = 0
        for value in prices_sorted:
            if target <= 0:
                break
            target -= value
            used += 1
        require(target <= 0 and max(used, single) <= self.size, "invalid lower bound")
        return single, max(used, single)

    def report(self, terms: list[Any]) -> dict[str, Any]:
        single, lower = self.bounds(terms)
        labels = self.panel.names
        return {
            "policy": self.policy,
            "scores_sha256": self.panel.digest,
            "items": len(self.panel.ids),
            "revealed": self.size,
            "single_pair_lower": single,
            "public_lower": lower,
            "verified_minimum": lower if lower == self.size else None,
            "scope": "Individual exact two-sided McNemar at .05. Assumes trusted scores and "
            "open labels. The bound ignores the contents of hidden commitments.",
            "pairs": [
                {"systems": [labels[i], labels[j]], "reject": bool(sign)}
                for (i, j), sign in zip(self.panel.pairs, self.signs, strict=True)
            ],
        }


def _greedy(panel: Panel, dropped: int, priority: list[float] | None = None) -> int:
    """Hide low-priority, low-incidence items first, breaking ties by index."""
    n = len(panel.ids)
    need, _ = thresholds(n)
    full = (1 << n) - 1
    opened = full
    incidence = [0] * n
    states = []
    for rank, (left, right) in enumerate(panel.sides):
        x, y = (left & ~dropped).bit_count(), (right & ~dropped).bit_count()
        states.append([x, y, x, y])
        for i in indices(left | right):
            incidence[i] |= 1 << rank
    for i in sorted(
        range(n), key=lambda j: (priority[j] if priority else 0, incidence[j].bit_count())
    ):
        bit = 1 << i
        step = 1 if bit & dropped else -1
        touched = []
        for j in indices(incidence[i]):
            pos = int(bool(panel.sides[j][1] & bit)) + (2 if step > 0 else 0)
            states[j][pos] += step
            touched.append((j, pos))
            x, y, a, b = states[j]
            if x < need[b] and y < need[a] and (a >= need[y] or b >= need[x]):
                for k, p in touched:
                    states[k][p] -= step
                break
        else:
            opened ^= bit
    return opened


def publish(
    scores: Path, labels: Path, top: int, policy: str, folder: Path, hide: Path | None = None
) -> dict[str, Any]:
    panel = Panel.load(scores.read_bytes(), top)
    require(bool(policy.strip()), "missing policy")
    flags = _labels(panel.ids, labels.read_bytes())
    require(all(flags.get(i) for i in panel.ids), "issuer needs every label")
    codes = bytes(int(flags[i]) for i in panel.ids)
    dropped = mask(i for i, v in enumerate(codes) if v)
    if hide is not None:
        skip = hide.read_text(encoding="utf-8").splitlines()
        require(len(set(skip)) == len(skip) and set(skip) <= set(panel.ids), "invalid hidden IDs")
        hidden = set(skip)
        visible = mask(i for i, item in enumerate(panel.ids) if item not in hidden)
    else:
        visible = _greedy(panel, dropped)
    view = Public.check(panel, visible & ~dropped, visible & dropped, policy)
    root, rows, frontier = _commit(codes, set(indices(visible)))
    anchor = encode(
        {"schema": SCHEMA, "scores": panel.digest, "top": top, "policy": policy, "root": root}
    )
    pin = _digest(anchor)
    proof = encode(
        {"schema": SCHEMA, "pin": pin, "rows": rows, "frontier": frontier, "signs": view.signs}
    )
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "anchor.json").write_bytes(anchor)
    (folder / "proof.json").write_bytes(proof)
    return {
        "sha256": pin,
        "revealed": view.size,
        "pairs": top,
        "instruction": "Share scores, anchor and proof. Send the trusted anchor digest independently.",
    }


def load_public(scores: Path, folder: Path, pin: str) -> Public:
    blob = (folder / "anchor.json").read_bytes()
    require(_digest(blob) == pin, "anchor differs from trusted digest")
    anchor = read_object(blob, {"schema", "scores", "top", "policy", "root"})
    proof = read_object(
        (folder / "proof.json").read_bytes(), {"schema", "pin", "rows", "frontier", "signs"}
    )
    require(
        anchor["schema"] == proof["schema"] == SCHEMA and proof["pin"] == pin,
        "wrong proof identity",
    )
    require(isinstance(anchor["policy"], str) and bool(anchor["policy"].strip()), "bad policy")
    _hex(anchor["root"], 32)
    panel = Panel.load(scores.read_bytes(), anchor["top"])
    require(panel.digest == anchor["scores"], "score table differs from anchor")
    rows, frontier = proof["rows"], proof["frontier"]
    require(isinstance(rows, list) and isinstance(frontier, list), "malformed paths")
    _authenticate(len(panel.ids), anchor["root"], rows, frontier)
    require(all(row[1] in (0, 1) for row in rows), "nonbinary flag")
    view = Public.check(
        panel,
        mask(i for i, v, _ in rows if v == 0),
        mask(i for i, v, _ in rows if v == 1),
        anchor["policy"],
    )
    require(
        isinstance(proof["signs"], list)
        and all(type(v) is int for v in proof["signs"])
        and proof["signs"] == view.signs,
        "claimed decisions differ",
    )
    return view


def verify_public(
    scores: Path, folder: Path, pin: str, weights: Path | None = None
) -> dict[str, Any]:
    view = load_public(scores, folder, pin)
    terms = []
    if weights is not None:
        obj = read_object(weights.read_bytes(), {"schema", "pin", "terms"})
        require(obj["schema"] == PRICE and obj["pin"] == pin, "wrong bound identity")
        terms = obj["terms"]
    return view.report(terms)
