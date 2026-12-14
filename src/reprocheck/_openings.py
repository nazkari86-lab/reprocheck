"""Salted binary-tree openings shared by both paired proof formats."""

from __future__ import annotations

import hashlib
import re
import secrets

from .paired import Cells


def _leaf(index: int, code: int, nonce: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + index.to_bytes(4, "big") + bytes([code]) + nonce).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _commit(codes: bytes, selected: set[int]) -> tuple[str, list[list], list[str]]:
    return _commit_sets(codes, [selected])[0]


def _commit_sets(codes: bytes, sets: list[set[int]]) -> list[tuple[str, list[list], list[str]]]:
    """Authenticate several subsets against one freshly salted vector."""
    salts = [secrets.token_bytes(16) for _ in codes]
    return [_open_set(codes, selected, salts) for selected in sets]


def _open_set(
    codes: bytes, selected: set[int], salts: list[bytes]
) -> tuple[str, list[list], list[str]]:
    opened, frontier, level = [], [], []
    for i, code in enumerate(codes):
        nonce = salts[i]
        level.append(_leaf(i, code, nonce))
        if i in selected:
            opened.append([i, code, nonce.hex()])
    # Frontier only contains siblings which are absent from the opened paths.
    # An unpaired last node is carried into the next level unchanged.
    while len(level) > 1:
        for i in sorted(selected):
            sibling = i ^ 1
            if sibling < len(level) and sibling not in selected:
                frontier.append(level[sibling].hex())
        selected = {i // 2 for i in selected}
        parents = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            parents.append(level[-1])
        level = parents
    return level[0].hex(), opened, frontier


def _hex(value: object, size: int) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(f"[0-9a-f]{{{size * 2}}}", value):
        raise ValueError("malformed proof digest or nonce")
    return bytes.fromhex(value)


def _authenticate(n: int, root: str, opened: list, frontier: list) -> Cells:
    known: dict[int, bytes] = {}
    counts = [0, 0, 0, 0]
    previous = -1
    for row in opened:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("malformed opening")
        i, code, nonce = row
        if (
            type(i) is not int
            or not previous < i < n
            or type(code) is not int
            or code not in range(4)
        ):
            raise ValueError("invalid or duplicate row")
        previous = i
        counts[code] += 1
        known[i] = _leaf(i, code, _hex(nonce, 16))

    cursor = 0
    while n > 1 and known:
        for i in sorted(known):
            sibling = i ^ 1
            if sibling < n and sibling not in known:
                if cursor >= len(frontier):
                    raise ValueError("missing sibling digest")
                known[sibling] = _hex(frontier[cursor], 32)
                cursor += 1
        known = {
            i // 2: _node(v, known[i + 1]) if i + 1 < n else v
            for i, v in known.items()
            if i % 2 == 0
        }
        n = (n + 1) // 2
    if cursor != len(frontier) or (known and known[0].hex() != root):
        raise ValueError("proof does not match the trusted root")
    return counts[0], counts[1], counts[2], counts[3]
