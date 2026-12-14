"""Verify an ordered prefix over every combination of permitted answer keys."""

from __future__ import annotations

from dataclasses import dataclass
from math import prod
from pathlib import Path

from .batch_order import assertions, rank
from .public_review import encode, read_object, require
from .review_draw import _digest

PANEL = {"classes", "models", "fixed", "rows"}
FIELDS = {"blocks"}
MAX_VALUES = 100_000


def _id(x) -> bool:
    return isinstance(x, str) and 1 <= len(x) <= 256 and x == x.strip()


def _unique_ids(items) -> bool:
    return isinstance(items, list) and all(_id(x) for x in items) and len(set(items)) == len(items)


@dataclass(frozen=True)
class Items:
    names: list[str]
    fixed: list[int]
    classes: int
    ids: list[str]
    old: list[int]
    predictions: list[list[int]]

    @classmethod
    def parse(cls, obj: dict) -> Items:
        require(type(obj) is dict and set(obj) == PANEL, "invalid panel fields")
        names, fixed, c, rows = (obj[k] for k in ("models", "fixed", "classes", "rows"))
        require(_unique_ids(names) and 2 <= len(names) <= 128, "expected 2 to 128 model names")
        require(type(c) is int and 2 <= c <= 64, "expected 2 to 64 classes")
        require(
            type(fixed) is list
            and len(fixed) == len(names)
            and all(type(x) is int and 0 <= x <= 10**9 for x in fixed),
            "invalid fixed hit vector",
        )
        require(
            isinstance(rows, list) and 1 <= len(rows) <= 1000, "expected 1 to 1000 edited items"
        )
        ids, old, predictions = [], [], []
        for row in rows:
            require(
                isinstance(row, list) and len(row) == 3, "expected ID, original key and responses"
            )
            item, key, values = row
            require(type(key) is int and 0 <= key < c, "invalid original key")
            require(
                isinstance(values, list)
                and len(values) == len(names)
                and all(type(x) is int and -1 <= x < c for x in values),
                "invalid responses",
            )
            ids.append(item)
            old.append(key)
            predictions.append(values)
        require(_unique_ids(ids), "invalid or repeated ID")
        return cls(names, fixed, c, ids, old, predictions)

    def valid(self, ids: list[int], key: list[int]) -> bool:
        return (
            type(key) is list
            and len(key) == len(ids)
            and all(
                type(v) is int and 0 <= v < self.classes and v != self.old[i]
                for i, v in zip(ids, key, strict=True)
            )
        )

    def hits(self, ids: list[int], key: list[int]) -> list[int]:
        counts = [0] * len(self.names)
        for i, v in zip(ids, key, strict=True):
            for j, x in enumerate(self.predictions[i]):
                counts[j] += int(x == v)
        return counts

    def totals(self, key: list[int]) -> list[int]:
        ix = list(range(len(self.ids)))
        require(self.valid(ix, key), "invalid corrected keys")
        return [b + z for b, z in zip(self.fixed, self.hits(ix, key), strict=True)]


@dataclass(frozen=True)
class Block:
    ids: list[int]
    options: list[list[int]]
    scores: list[list[int]]


def parse_blocks(items: Items, obj: dict) -> list[Block]:
    require(
        type(obj) is dict and set(obj) == FIELDS and type(obj["blocks"]) is list, "expected blocks"
    )
    unseen = {v: i for i, v in enumerate(items.ids)}
    blocks = []
    size = 0
    for b in obj["blocks"]:
        if not isinstance(b, dict) or set(b) != {"items", "options"}:
            raise ValueError("invalid block")
        keys, opts = b["items"], b["options"]
        require(
            _unique_ids(keys) and bool(keys) and all(v in unseen for v in keys),
            "unknown or repeated item",
        )
        ids = [unseen.pop(v) for v in keys]
        if not isinstance(opts, list) or not 1 <= len(opts) <= 1024:
            raise ValueError("invalid option count")
        size += len(opts) * len(ids)
        require(
            size <= MAX_VALUES and all(items.valid(ids, opt) for opt in opts),
            "invalid or excessive alternatives",
        )
        require(len(set(map(tuple, opts))) == len(opts), "repeated alternative")
        blocks.append(Block(ids, opts, [items.hits(ids, opt) for opt in opts]))
    require(not unseen, "incomplete item coverage")
    return blocks


def certify(items: Items, data: dict, k: int) -> dict:
    blocks = parse_blocks(items, data)

    def completion(choice: list[int]) -> list[int]:
        key = [-1] * len(items.ids)
        for b, q in zip(blocks, choice, strict=True):
            for i, value in zip(b.ids, b.options[q], strict=True):
                key[i] = value
        return key

    def named(groups):
        return [[items.names[j] for j in g] for g in groups]

    start = [0] * len(blocks)
    tiers = rank(items.totals(completion(start)), k)
    forced = {}
    for b in blocks:
        for r, i in enumerate(b.ids):
            values = {opt[r] for opt in b.options}
            if len(values) == 1:
                forced[items.ids[i]] = values.pop()
    margins = []
    witness = None
    for a, b, t in assertions(tiers, len(items.names), k):
        val = items.fixed[a] - items.fixed[b]
        choices = []
        for block in blocks:
            gap, q = min((s[a] - s[b], q) for q, s in enumerate(block.scores))
            val += gap
            choices.append(q)
        margins.append(
            {"left": items.names[a], "right": items.names[b], "required": t, "minimum": val}
        )
        if val < t and witness is None:
            other = rank(items.totals(completion(choices)), k)
            require(other != tiers, "invalid counterexample")
            witness = {
                "first": start,
                "order": named(tiers),
                "second": choices,
                "alternative": named(other),
            }
    return {
        "status": "undetermined" if witness else "certified",
        "top": k,
        "order": None if witness else named(tiers),
        "counterexample": witness,
        "comparisons": margins,
        "fixed_keys": forced,
        "edited_items": len(items.ids),
        "possible_keys": str(prod(len(b.options) for b in blocks)),
        "scope": "Trusted predictions, unchanged hit totals and membership. Each block permits one whole option. Counts describe logical ambiguity, not privacy or correctness of labels.",
    }


def inspect_files(panel: Path, options: Path, k: int, pin: str | None) -> dict:
    source = panel.read_bytes()
    evidence = options.read_bytes()
    stamp = _digest(encode({"panel": _digest(source), "options": _digest(evidence), "top": k}))
    require(pin is None or stamp == pin, "changed panel, allowed keys or cutoff")
    try:
        items = Items.parse(read_object(source, PANEL))
        result = certify(items, read_object(evidence, FIELDS), k)
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
    return {**result, "sha256": stamp}
