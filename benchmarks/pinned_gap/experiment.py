"""Re-enroll, issue, and independently replay all archived public OpenML panels."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

from roster import digest, need, read_packets, rows, run, verify_packet

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "conditional_gap"
sys.path.insert(0, str(BASE))
from acquire import encode  # noqa: E402
from forecast import tables  # noqa: E402
from score import run as check_sources, validate  # noqa: E402
from reprocheck.conditional_gap import inspect_gap, plan  # noqa: E402


def sources(folder):
    check_sources(folder, False)
    panels = tables(folder)
    answers, _ = validate(folder)
    for name, public in sorted(panels.items()):
        task = name.split("/")[0]
        predictions = public["rows"]
        key = "".join(answers[task][i] for i in public["ids"])
        yield (
            name,
            encode(dict(models=["REPTree", "NaiveBayes"], rows=predictions)),
            encode(dict(labels=key)),
            predictions,
        )


def fresh(folder, name, content):
    with (folder / name).open("xb") as out:
        out.write(content)


def enroll(binary, folder, out):
    out.mkdir(mode=0o700)
    items = []
    for j, (name, p, y, _) in enumerate(sources(folder)):
        f = out / str(j)
        f.mkdir(mode=0o700)
        fresh(f, "p", p)
        fresh(f, "y", y)
        pin = run(binary, "gap-enroll", f / "p", f / "y", name, f / "a", f / "s")
        need((f / "s").stat().st_mode & 0o077 == 0, "private file permissions")
        items.append([p.decode(), (f / "a").read_text(), pin, ""])
    roster = rows(items)
    fresh(out, "roster.txt", roster)
    print("PIN", digest(roster), len(items))


def issue(binary, out, expected):
    raw = (out / "roster.txt").read_bytes()
    need(digest(raw) == expected, "roster mismatch before issue")
    packets = []
    for i, line in enumerate(raw.decode().splitlines()):
        slot, pin = line.split()
        f = out / str(i)
        run(binary, "gap-issue", f / "p", f / "a", pin, f / "s", f / "r")
        packet = [(f / "p").read_text(), (f / "a").read_text(), pin, (f / "r").read_text()]
        need(json.loads(packet[1])["slot"] == slot, "swapped slot")
        packets.append(packet)
    need(rows(packets) == raw, "output roster mismatch")
    fresh(out, "packets.json", encode(packets))
    print("ISSUED", len(packets), digest((out / "packets.json").read_bytes()))


def alternative(binary, folder, packet, name, preds, t):
    # A genuinely different key yielding the opposite decision for these predictions.
    bits = []
    for pair in preds:
        bits.append(pair[0] if pair[0] == pair[1] or t > 0 else pair[1])
        t -= int(pair[0] != pair[1])
    p, a, pin, _ = packet
    fresh(folder, "p", p.encode())
    fresh(folder, "y", encode(dict(labels="".join(bits))))
    other = run(binary, "gap-enroll", folder / "p", folder / "y", name, folder / "a", folder / "s")
    run(binary, "gap-issue", folder / "p", folder / "a", other, folder / "s", folder / "r")
    return [p, (folder / "a").read_text(), other, (folder / "r").read_text()]


def old(panel, key=None, report=None):
    return inspect_gap(panel, None, 1, 2, "5/4", key, report)


def audit(binary, folder, bundle, expected):
    raw = (bundle / "roster.txt").read_bytes()
    packets = read_packets(bundle / "packets.json")
    need(rows(packets) == raw and digest(raw) == expected, "roster mismatch")
    lines = raw.splitlines(keepends=True)
    counts = Counter()
    sizes = []
    for i, ((name, p, y, preds), packet) in enumerate(zip(sources(folder), packets, strict=True)):
        panel, anchor, pin, report = packet
        need(panel.encode() == p and json.loads(anchor)["slot"] == name, "public panel drift")
        d = sum(r[0] != r[1] for r in preds)
        gaps = plan(d).gaps("optimal")
        need(json.loads(anchor)["gap_mask"] == sum(1 << g for g in gaps), "wrong compiled policy")
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            result = verify_packet(binary, work, packet)
            bit = result["certified"]
            need(
                result["disagreements"] == d and result["rows"] == len(preds),
                "wrong verifier shape",
            )
            fresh(work, "truth", y)
            legacy = old(work / "panel", key=work / "truth")
            need(legacy["certified"] is bit, "contradictory outputs")
            fresh(work, "legacy", encode({**legacy, "certified": not bit}))
            try:
                old(work / "panel", report=work / "legacy")
                reachable = True
            except ValueError as err:
                need("unreachable gap report" in str(err), "unexpected legacy error")
                reachable = False
            opp = [t for t in range(d + 1) if (abs(2 * t - d) in gaps) != bit]
            need(reachable == bool(opp), "reachability")
            counts["legacy_opposite_allowed"] += int(reachable)
            forged = report.replace(
                '"certified":true' if bit else '"certified":false',
                '"certified":false' if bit else '"certified":true',
            )
            need(forged != report, "bit mutation")
            verify_packet(binary, work, [panel, anchor, pin, forged], reject=True)
            counts["opposite_rejected"] += 1
            if opp:
                other = alternative(binary, work, packet, name, preds, opp[0])
                need(
                    verify_packet(binary, work, other)["certified"] is not bit,
                    "control must pass on its own enrollment",
                )
                need(
                    verify_packet(binary, work, [panel, other[1], pin, other[3]], reject=True)
                    == "REJECT report context",
                    "substitution",
                )
                need(
                    verify_packet(
                        binary,
                        work,
                        [panel, anchor, pin, other[3].replace(other[2], pin)],
                        reject=True,
                    )
                    == "REJECT invalid disjunction",
                    "rebound proof",
                )
                counts["valid_counterclaims_rejected"] += 1
            counts["verified"] += 1
            counts["certified" if bit else "abstained"] += 1
            counts["rows"] += len(preds)
            counts["disagreements"] += d
            need(digest(b"".join(lines[:i] + lines[i + 1 :])) != expected, "undetected omission")
            counts["missing_certificates" if bit else "missing_abstentions"] += 1
            sizes.append(
                [
                    len(anchor),
                    len(report),
                    len(json.loads(anchor)["binary"]) // 2,
                    len(json.loads(report)["proof"]) // 2,
                ]
            )
    for changed in [packets[::-1], packets + [packets[0]], [packets[1], *packets[1:]]]:
        try:
            rows(changed)
        except ValueError:
            counts["order_or_duplication_rejected"] += 1
            continue
        raise ValueError("roster must reject duplicate and reordered slots")
    stats = {}
    for key, vs in zip(
        ["anchor_json", "report_json", "binary_proof", "outcome_proof"],
        zip(*sizes, strict=True),
        strict=True,
    ):
        stats[key] = {"min": min(vs), "max": max(vs), "sum": sum(vs)}
    results = {"counts": dict(counts), "bytes": stats}
    print(json.dumps(results, indent=2, sort_keys=True))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["enroll", "issue", "audit"])
    parser.add_argument("binary", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    tool = args.binary.resolve()
    if args.action == "enroll":
        enroll(tool, args.raw, args.output)
    elif args.action == "issue":
        issue(tool, args.output, args.root)
    else:
        results = audit(tool, args.raw, args.output, args.root)
        if args.save:
            fresh(args.save.parent, args.save.name, encode(results))
        else:
            need(encode(results) == (HERE / "results.json").read_bytes(), "outcome drift")
