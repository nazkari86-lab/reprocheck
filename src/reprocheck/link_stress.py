"""Sharp paired gap bounds when up to k linkage blocks may be unpaired."""

from pathlib import Path

from .link_bounds import Block, _read, check, endpoint, verdict


def _extreme(block: Block, sign: int) -> int:
    return check(block, endpoint(block, sign), sign)


def _independent(block: Block) -> tuple[int, int]:
    # Codes in the CSV are nonnegative, so -1 never hits a label.
    a_only = [(a, -1, labels) for a, _, labels in block]
    b_only = [(b, -1, labels) for _, b, labels in block]
    return (
        _extreme(a_only, 1) - _extreme(b_only, -1),
        _extreme(a_only, -1) - _extreme(b_only, 1),
    )


def stress_csv(path: Path) -> dict:
    """Bound A minus B for at most k independently permuted blocks.

    Block numbers are one based, in order of first appearance in the CSV.
    Critical blocks form one minimum size set that removes the initial strict
    lead; ties in loss are resolved by input order. An empty list means there
    was no initial strict lead or it survives all damage.
    """
    blocks, digest = _read(path)
    shared_lo = shared_hi = 0
    losses: list[tuple[int, int]] = []
    gains: list[tuple[int, int]] = []
    for index, block in enumerate(blocks, 1):
        lo, hi = _extreme(block, 1), _extreme(block, -1)
        independent_lo, independent_hi = _independent(block)
        shared_lo += lo
        shared_hi += hi
        losses.append((lo - independent_lo, index))
        gains.append((independent_hi - hi, index))
    losses.sort(key=lambda item: (-item[0], item[1]))
    gains.sort(key=lambda item: (-item[0], item[1]))
    lo, hi = shared_lo, shared_hi
    curve = [{"k": 0, "min_gap": lo, "max_gap": hi, "order": verdict(lo, hi)}]
    for k, ((loss, _), (gain, _)) in enumerate(zip(losses, gains), 1):
        lo -= loss
        hi += gain
        curve.append({"k": k, "min_gap": lo, "max_gap": hi, "order": verdict(lo, hi)})
    a_wins, b_wins = shared_lo > 0, shared_hi < 0
    first_loss = (
        next(
            (p["k"] for p in curve if not (p["min_gap"] > 0 if a_wins else p["max_gap"] < 0)),
            None,
        )
        if a_wins or b_wins
        else 0
    )
    critical = []
    if first_loss:
        ranked = losses if a_wins else gains
        critical = sorted(index for _, index in ranked[:first_loss])
    return {
        "sha256": digest,
        "blocks": len(blocks),
        "rows": sum(map(len, blocks)),
        "retained": sum(bool(labels) for block in blocks for _, _, labels in block),
        "first_loss": first_loss,
        "critical_blocks": critical,
        "curve": curve,
    }
