"""Exact hit-count sensitivity to shared answer keys and translation-specific overrides."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from itertools import accumulate
from pathlib import Path
import re
from typing import Any

from .public_review import encode, read_object, require

LETTERS = "ABCDEFGHIJ"
SCHEMA = "reprocheck.translations.v1"
Item = tuple[str, str, list[str]]
Option = tuple[int, int, int, str]
Panel = dict[str, Any]


def _valid(x: Any) -> bool:
    return isinstance(x, str) and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", x))


def validate(obj: Panel) -> None:
    require(set(obj) == {"models", "languages", "items"}, "unexpected panel fields")
    models, langs, items = obj["models"], obj["languages"], obj["items"]
    for field, low, high in ((models, 2, 12), (langs, 1, 10)):
        require(
            type(field) is list
            and low <= len(field) <= high
            and all(map(_valid, field))
            and len(set(field)) == len(field),
            "invalid names",
        )
    require(type(items) is list and 1 <= len(items) <= 3000, "invalid item count")
    seen: set[str] = set()
    for item in obj["items"]:
        require(type(item) is list and len(item) == 3, "invalid item")
        idx, key, rows = list(item)
        require(_valid(idx) and idx not in seen, "invalid or duplicate item ID")
        seen.add(idx)
        require(type(key) is str and len(key) == 1 and key in LETTERS, "invalid key")
        require(
            type(rows) is list
            and len(rows) == len(langs)
            and all(
                type(s) is str and len(s) == len(models) and re.fullmatch("[A-J-]+", s)
                for s in rows
            ),
            "invalid response matrix",
        )


def _needed(m: int, z: int) -> int:
    # z = m minus the number of leader-only hits with a valid rival answer.
    return max(0, (m + 1) // 2, z)


def _prune(choices: list[Option]) -> list[Option]:
    frontier = []
    best = None
    for opt in sorted(choices, reverse=True):
        a, z, _, _ = opt
        if (a > 0 or z > 0) and (best is None or z > best):
            frontier.append(opt)
            best = z
    return frontier


def _fallback(
    groups: list[list[Option]], end: int, m: int, z: int
) -> dict[int, tuple[int, tuple[Option, ...]]]:
    # For each exact cost and first-coordinate saving, retain the best second
    # coordinate and its witness. A weakly smaller pair can never help later.
    layers: list[dict[int, tuple[int, tuple[Option, ...]]]] = [{} for _ in range(end + 1)]
    layers[0][0] = (0, ())
    for idx, group in enumerate(groups):
        for j in range(min(end, idx + 1), 0, -1):
            target = layers[j]
            for a, (b, path) in layers[j - 1].items():
                for opt in group:
                    x, y = a + opt[0], b + opt[1]
                    if x not in target or y > target[x][0]:
                        target[x] = (y, path + (opt,))
            best = None
            for x in sorted(target, reverse=True):
                if best is not None and best >= target[x][0]:
                    del target[x]
                else:
                    best = target[x][0]
    result = {}
    incumbent = (_needed(m, z), ())
    for j, layer in enumerate(layers):
        for a, (b, path) in layer.items():
            val = _needed(m - a, z - b)
            if val < incumbent[0]:
                incumbent = (val, path)
        result[j] = incumbent
    return result


@dataclass
class Curve:
    local: list[int]
    prefixes: list[tuple[int, int]]
    first: list[Option]
    second: list[Option]
    extra: dict[int, tuple[Option, ...]]
    shortcut: list[int]

    def radius(self, local: int) -> int | None:
        return next((j for j, x in enumerate(self.local) if x <= local), None)

    def edits(self, q: int) -> tuple[Option, ...]:
        if q in self.extra:
            return self.extra[q]
        which, k = self.prefixes[q]
        return tuple((self.first if which == 0 else self.second)[:k])


def _curve(groups: list[list[Option]], m: int, z: int) -> Curve:
    first = sorted([max(group) for group in groups if max(group)[0] >= 0], reverse=True)

    def by_z(opt: Option) -> Option:
        return opt[1], opt[0], opt[2], opt[3]

    second = sorted(
        [opt for g in groups if (opt := max(g, key=by_z))[1] >= 0], key=by_z, reverse=True
    )

    def prefix(order: list[Option], j: int) -> list[int]:
        return list(accumulate((x[0] if j == 0 else x[1] for x in order), initial=0))

    a, b = prefix(first, 0), prefix(first, 1)
    c, e = prefix(second, 0), prefix(second, 1)
    local = []
    selected = []
    unresolved = []
    shortcut = []
    for q in range(len(groups) + 1):
        i, j = min(q, len(first)), min(q, len(second))
        floor = _needed(m - a[i], z - e[j])
        shortcut.append(_needed(m - a[i], 0))
        x, y = _needed(m - a[i], z - b[i]), _needed(m - c[j], z - e[j])
        selected.append((0, i) if x <= y else (1, j))
        local.append(min(x, y))
        if min(x, y) > floor:
            unresolved.append(q)
        if floor == 0:
            break
    extra = {}
    if unresolved:
        exact = _fallback(groups, unresolved[-1], m, z)
        for q in unresolved:
            local[q], extra[q] = exact[q]
    return Curve(local, selected, first, second, extra, shortcut)


def _worst(w: str, v: str, old: str, letters: str = LETTERS) -> str:
    if w == v:
        return old
    if v != "-":
        return v
    return letters[1] if w == letters[0] else letters[0]


def profiles(
    items: list[Item], winner: int, rival: int, slots: dict[str, str] | None = None
) -> tuple[Curve, Curve]:
    common = []
    loose = []
    m = z = 0
    for i, (idx, key, rows) in enumerate(items):
        letters = slots[idx] if slots else LETTERS
        scores = [0] * 10
        unit = [0] * 10
        worst = 0
        code = ""
        for row in rows:
            u, v = row[winner], row[rival]
            code += _worst(u, v, key, letters)
            if u == v:
                continue
            if u != "-":
                scores[ord(u) - 65] += 1
                if v == "-":
                    unit[ord(u) - 65] += 1
            if v != "-":
                scores[ord(v) - 65] -= 1
                unit[ord(v) - 65] -= 1
                worst -= 1
        pos = ord(key) - 65
        x, y = scores[pos], unit[pos]
        m += x
        z += y
        choices = _prune(
            [
                (x - scores[j], y - unit[j], i, k)
                for j, k in enumerate(LETTERS)
                if j != pos and k in letters
            ]
        )
        if choices:
            common.append(choices)
        if x > worst:
            loose.append([(x - worst, y - worst, i, code)])
    require(m >= 0, "comparison direction")
    return _curve(common, m, z), _curve(loose, m, z)


def witness(
    items: list[Item],
    languages: list[str],
    w: int,
    v: int,
    curve: Curve,
    q: int,
    slots: dict[str, str] | None = None,
) -> dict[str, Any]:
    changes = {i: k for _, _, i, k in curve.edits(q)}
    overrides = []
    margin = 0
    for i, (idx, key, rows) in enumerate(items):
        for j, row in enumerate(rows):
            new = changes.get(i, key)
            target = new[0] if len(new) == 1 else new[j]
            u, r = row[w], row[v]
            x = int(u == target) - int(r == target)
            margin += x
            worst = _worst(u, r, target, slots[idx] if slots else LETTERS)
            gain = x - int(u == worst) + int(r == worst)
            if gain > 0:
                overrides.append((-gain, idx, languages[j], worst))
    selected = sorted(overrides)[: curve.local[q]]
    return dict(
        shared=[[items[i][0], c] for i, c in sorted(changes.items())],
        local=[[k, lang, y] for _, k, lang, y in selected],
        margin_after=margin + sum(a for a, *_ in selected),
    )


def normalize_items(obj: Panel) -> tuple[list[Item], dict[str, str]]:
    if not isinstance(obj.get("items"), list):
        raise ValueError("invalid item")
    raw: list[list[Any]] = obj["items"]
    require(all(isinstance(row, list) and len(row) in (3, 4) for row in raw), "invalid item")
    validate(dict(obj, items=[row[:3] for row in raw]))
    slots = {}
    items: list[Item] = []
    for item in raw:
        idx, key, rows = item[:3]
        letters = item[3] if len(item) == 4 else LETTERS
        require(
            type(letters) is str
            and 2 <= len(letters) <= 10
            and key in letters
            and letters == "".join(c for c in LETTERS if c in letters),
            "invalid available choices",
        )
        slots[idx] = letters
        items.append((idx, key, ["".join(c if c in letters else "-" for c in row) for row in rows]))
    return items, slots


def summarize(obj: Panel, common: int, local: int) -> dict[str, Any]:
    items, slots = normalize_items(obj)
    names, langs = obj["models"], obj["languages"]
    require(
        type(common) is int
        and 0 <= common <= len(items)
        and type(local) is int
        and 0 <= local <= len(items) * len(langs),
        "invalid edit budget",
    )
    hits = [sum(row[k] == key for _, key, rows in items for row in rows) for k in range(len(names))]
    w = hits.index(max(hits))
    unique = hits.count(hits[w]) == 1
    report: dict[str, Any] = dict(
        schema=SCHEMA,
        panel_sha256=sha256(encode(obj)).hexdigest(),
        sources=common,
        overrides=local,
        models=names,
        hits=hits,
        leader=names[w] if unique else None,
        survives=False,
        radius=0,
        comparisons=[],
    )
    if not unique:
        return report
    radii = []
    for v in range(len(names)):
        if v == w:
            continue
        exact, loose = profiles(items, w, v, slots)
        q = exact.radius(local)
        if q is not None:
            radii.append(q)
        report["comparisons"].append(
            dict(
                rival=names[v],
                margin=hits[w] - hits[v],
                radius=q,
                independent_radius=loose.radius(local),
                required_local=exact.local[min(common, len(exact.local) - 1)],
                minimum_at_radius=None if q is None else exact.local[q],
                previous_minimum=None if q is None or not q else exact.local[q - 1],
                example=None if q is None else witness(items, langs, w, v, exact, q, slots),
            )
        )
    radius = min(radii, default=None)
    report.update(radius=radius, survives=radius is None or radius > common)
    return report


def _read(path: Path, fields: set[str], limit: int = 16_000_000) -> Panel:
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(len(raw) <= limit, "oversized input")
    try:
        return read_object(raw, fields)
    except RecursionError as exc:
        raise ValueError("excess nesting") from exc


def inspect_translations(
    path: Path, common: int, local: int, expected: str | None, check: Path | None
) -> Panel:
    result = summarize(_read(path, {"models", "languages", "items"}), common, local)
    require(expected is None or result["panel_sha256"] == expected, "panel hash mismatch")
    if check is not None:
        proof = _read(check, set(result), max(16_000_000, len(encode(result)) * 3))
        require(encode(proof) == encode(result), "incorrect recomputed audit")
        return dict(verified=True, panel_sha256=result["panel_sha256"], survives=result["survives"])
    return result
