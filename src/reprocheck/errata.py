"""A fixed set of adjudications that determines every win, tie and loss."""

from __future__ import annotations

from hashlib import sha256
from itertools import combinations
from pathlib import Path
from typing import Any

from .public_review import encode, require
from .translations import _read, _valid, normalize_items

Panel = dict[str, Any]
FIELDS = {"models", "languages", "subjects", "edits"}


def _validate(panel: Panel) -> Panel:
    require(set(panel) == FIELDS, "unexpected audit fields")
    subjects = panel["subjects"]
    require(type(subjects) is dict and 0 < len(subjects) <= 32, "invalid subjects")
    keys: dict[str, str] = {}
    slots: dict[str, str] = {}
    normalized = {}
    for name, items in subjects.items():
        require(_valid(name) and name != "*", "invalid subject")
        normalized[name], choices = normalize_items(
            dict(models=panel["models"], languages=panel["languages"], items=items)
        )
        slots.update(choices)
        for k, key, _ in normalized[name]:
            require(k not in keys, "reused source")
            keys[k] = key
        require(len(keys) <= 25000, "too many items")
    edits = panel["edits"]
    require(type(edits) is list and len(edits) <= 128, "invalid edit count")
    seen = set()
    for edit in edits:
        if not isinstance(edit, list) or len(edit) != 2:
            raise ValueError("invalid edit")
        k, alt = edit
        require(_valid(k) and k in keys and k not in seen, "unknown or repeated source")
        require(
            type(alt) is str and len(alt) == 1 and alt in slots[k] + "~" and alt != keys[k],
            "invalid action",
        )
        seen.add(k)
    return normalized


def sign(x: int) -> int:
    return (x > 0) - (x < 0)


def _witness(steps: dict[str, int], skip: str, gap: int) -> list[str]:
    """A shortest context. Normalizing to absolute gains is unnecessary here."""
    paths = {0: 0}
    ordered = [k for k, d in steps.items() if k != skip and d]
    for i, k in enumerate(ordered):
        for val, mask in list(paths.items()):
            to = val + steps[k]
            if to not in paths or paths[to].bit_count() > mask.bit_count() + 1:
                paths[to] = mask | (1 << i)
    best = min(
        (mask for val, mask in paths.items() if sign(gap + val) != sign(gap + val + steps[skip])),
        key=lambda m: (m.bit_count(), m),
    )
    return [k for i, k in enumerate(ordered) if best >> i & 1]


def influence(gap: int, steps: dict[str, int]) -> dict[str, Any] | None:
    """Integer counts under every binary resolution, including all zero steps."""
    lo = gap + sum(min(d, 0) for d in steps.values())
    hi = gap + sum(max(d, 0) for d in steps.values())
    if sign(lo) == sign(hi):
        return None
    hist = [1]
    for d in steps.values():
        a = abs(d)
        hist.extend([0] * a)
        for i in reversed(range(a, len(hist))):
            hist[i] += hist[i - a]
    pivotal = {}
    cache: dict[int, int] = {}
    for k, d in steps.items():
        a = abs(d)
        if not a:
            continue
        if a not in cache:
            # Divide exactly by 1+x^a. A tie at either endpoint counts.
            q: list[int] = []
            for i in range(len(hist) - a):
                q.append(hist[i] - (q[i - a] if i >= a else 0))
            cache[a] = sum(q[max(0, -lo - a) : 1 - lo])
        if cache[a]:
            pivotal[k] = str(cache[a])
    return dict(
        low=lo,
        high=hi,
        changed=str(sum(n for i, n in enumerate(hist) if sign(i + lo) != sign(gap))),
        pivotal=pivotal,
    )


def summarize_errata(panel: Panel) -> Panel:
    subjects = _validate(panel)
    models = panel["models"]
    languages = panel["languages"]
    edits = dict(panel["edits"])
    n = len(models)
    scopes = []
    required: dict[str, Any] = {}
    touched: set[str] = set()
    singles: set[str] = set()
    blocks = sorted(subjects.items())
    if len(blocks) > 1:
        blocks.append(("*", [row for data in subjects.values() for row in data]))
    for subject, items in blocks:
        ranges = [(s, [j]) for j, s in enumerate(languages)]
        if len(languages) > 1:
            ranges.append(("*", list(range(len(languages)))))
        for lang, cols in ranges:
            old = [0] * n
            increments: dict[str, list[int]] = {}
            for k, y, rows in items:
                target = edits.get(k)
                change = [0] * n
                for j in cols:
                    for i, answer in enumerate(rows[j]):
                        old[i] += answer == y
                        if target is not None:
                            change[i] += int(answer == target) - int(answer == y)
                if target is not None:
                    increments[k] = change
                    if len(set(change)) > 1:
                        touched.add(k)
            final = [v + sum(ds[i] for ds in increments.values()) for i, v in enumerate(old)]
            sensitive = []
            for a, b in combinations(range(n), 2):
                gap = old[a] - old[b]
                steps = {k: delta[a] - delta[b] for k, delta in increments.items()}
                out = influence(gap, steps)
                if out is None:
                    continue
                sensitive.append(dict(pair=[a, b], **out))
                for k in out["pivotal"]:
                    single = sign(gap) != sign(gap + steps[k])
                    if single:
                        singles.add(k)
                    if k in required and (not single or not required[k]["also"]):
                        continue
                    context = [] if single else _witness(steps, k, gap)
                    before = gap + sum(steps[i] for i in context)
                    required[k] = dict(
                        subject=subject,
                        language=lang,
                        pair=[a, b],
                        also=context,
                        keep=before,
                        accept=before + steps[k],
                    )
            scopes.append(
                dict(
                    subject=subject,
                    language=lang,
                    n=len(items) * len(cols),
                    decisions=len(increments),
                    before=old,
                    after=final,
                    sensitive=sensitive,
                )
            )
    return dict(
        schema="reprocheck.errata.v1",
        panel_sha256=sha256(encode(panel)).hexdigest(),
        minimum=len(required),
        required=required,
        omitted=sorted(set(edits) - required.keys()),
        nonzero=sorted(touched),
        alone=sorted(singles),
        scopes=scopes,
    )


def inspect_errata(path: Path, expected: str | None, check: Path | None) -> Panel:
    result = summarize_errata(_read(path, FIELDS))
    require(expected is None or result["panel_sha256"] == expected, "panel hash mismatch")
    if check is not None:
        proof = _read(check, set(result), max(16_000_000, len(encode(result)) * 3))
        require(encode(proof) == encode(result), "incorrect recomputed audit")
        return dict(verified=True, panel_sha256=result["panel_sha256"], minimum=result["minimum"])
    return result
