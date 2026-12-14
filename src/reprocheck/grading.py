"""Check the implication (item, processed answer) -> binary grade.

No claim about the correct grade is made. A consistent assignment must give
each disputed group one grade shared across all models. Uncontested grades
and empty-answer scores stay fixed.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from .paired import MAX_ITEMS, exact_p, significance_level
from .paired_missing import PartialPairs

Key = tuple[str, str]
GROUPED = re.compile(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+")


def same_integer(answer: str, reference: str) -> bool:
    """Strictly grouped versus plain ASCII integer spellings, with no other edits."""
    plain, grouped = sorted((answer, reference), key=len)
    return GROUPED.fullmatch(grouped) is not None and grouped.replace(",", "") == plain


class GradingAudit:
    def __init__(self) -> None:
        self.by_model: dict[str, dict[str, tuple[str | None, int]]] = defaultdict(dict)
        self.counts: dict[Key, list[int]] = defaultdict(lambda: [0, 0])
        self.references: dict[str, set[str]] = defaultdict(set)
        self.items: set[str] = set()
        self.empty = 0
        self.numeric: dict[Key, tuple[str, str]] = {}

    def add(
        self, item: str, model: str, answer: str | None, score: int, reference: str | None = None
    ) -> None:
        if not all(isinstance(x, str) and x.strip() for x in (item, model)):
            raise ValueError("item_id and model_id must be nonempty")
        if type(score) is not int or score not in (0, 1):
            raise ValueError("score must be 0 or 1")
        if (answer is not None and not isinstance(answer, str)) or (
            reference is not None and not isinstance(reference, str)
        ):
            raise ValueError("answer and reference must be text or absent")
        if item in self.by_model[model]:
            raise ValueError("duplicate model and item")
        if reference is not None and reference.strip():
            self.references[item].add(reference)
            if not score and answer and same_integer(answer, reference):
                self.numeric[item, model] = (answer, reference)
        if answer is not None and answer.strip():
            self.counts[item, answer][score] += 1
        else:
            self.empty += 1
            answer = None
        self.by_model[model][item] = (answer, score)
        self.items.add(item)

    def summary(self) -> dict:
        if not self.items:
            raise ValueError("no grades")
        disputed = []
        examples: dict[tuple[str, str, int], str] = {}
        for model in sorted(self.by_model):
            for item, (parsed, score) in self.by_model[model].items():
                if parsed is not None and all(self.counts[item, parsed]):
                    examples.setdefault((item, parsed, score), model)
        for (item, answer), (zero, one) in sorted(self.counts.items()):
            if zero and one:
                disputed.append(
                    {
                        "item": item,
                        "answer": answer,
                        "zero": zero,
                        "one": one,
                        "minimum_edits": min(zero, one),
                        "zero_example": examples[item, answer, 0],
                        "one_example": examples[item, answer, 1],
                    }
                )
        varying = {item: sorted(v) for item, v in self.references.items() if len(v) > 1}
        return {
            "items": len(self.items),
            "systems": len(self.by_model),
            "records": sum(map(len, self.by_model.values())),
            "unparsed": self.empty,
            "absent_records": len(self.items) * len(self.by_model)
            - sum(map(len, self.by_model.values())),
            "answer_groups": len(self.counts),
            "repeated_groups": sum(sum(v) > 1 for v in self.counts.values()),
            "conflicting_groups": len(disputed),
            "conflicts": disputed,
            "rows_in_conflicts": sum(row["zero"] + row["one"] for row in disputed),
            "minimum_score_edits": sum(row["minimum_edits"] for row in disputed),
            "varying_references": dict(sorted(varying.items())),
            "equivalent_integer_zeros": len(self.numeric),
            "integer_candidates": [
                {"item": i, "system": m, "answer": x, "reference": ref}
                for (i, m), (x, ref) in sorted(self.numeric.items())
            ],
        }

    def _grade(self, item: str, data: tuple[str | None, int], cheapest: bool) -> int | None:
        answer, score = data
        if answer is None:
            return score
        zeros, ones = self.counts[item, answer]
        if not zeros or not ones:
            return score
        if cheapest and zeros != ones:
            return int(ones > zeros)
        return None

    def compare(self, a: str, b: str, alpha: str = "0.05") -> dict:
        level = significance_level(alpha)
        if a == b or a not in self.by_model or b not in self.by_model:
            raise ValueError("choose two different observed systems")
        left, right = self.by_model[a], self.by_model[b]
        if len(self.items) > MAX_ITEMS:
            raise ValueError(f"comparison supports at most {MAX_ITEMS} items")
        if left.keys() != self.items or right.keys() != self.items:
            raise ValueError("both systems must cover the full item set")

        def report(convert: bool) -> dict:
            counts = Counter(
                (
                    1 if convert and (i, a) in self.numeric else left[i][1],
                    1 if convert and (i, b) in self.numeric else right[i][1],
                )
                for i in self.items
            )
            x, y = counts[1, 0], counts[0, 1]
            p = exact_p(x, y)
            return {
                "gap": x - y,
                "discordant": [x, y],
                "p": float(p),
                "decision": "reject" if p <= level else "retain",
            }

        result: dict = {"systems": [a, b], "observed": report(False)}
        if self.numeric:
            result["accept_integer_equivalents"] = report(True)
        for scope, cheapest in (("consistent", False), ("fewest_edits", True)):
            shared = 0
            rows = []
            for i in self.items:
                sa = self._grade(i, left[i], cheapest)
                sb = self._grade(i, right[i], cheapest)
                if sa is None and sb is None and left[i][0] == right[i][0]:
                    # Whatever the common grade, this joint outcome is a tie.
                    shared += 1
                    rows.append((0, 0))
                else:
                    rows.append((sa, sb))
            limits = PartialPairs.from_rows(rows).analyze(alpha)
            limits["shared_unknown_ties"] = shared
            limits["independent_score_choices"] = (
                limits.pop("missing_pairs") + limits["both_missing"]
            )
            del limits["both_missing"]
            result[scope] = limits
        return result


def read_grades(path: Path) -> GradingAudit:
    audit = GradingAudit()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        names = rows.fieldnames or []
        answers = set(names) & {"answer", "cleaned_response"}
        references = set(names) & {"reference", "label"}
        if (
            len(names) != len(set(names))
            or len(answers) != 1
            or len(references) > 1
            or not {"item_id", "model_id", "score"} <= set(names)
        ):
            raise ValueError("need item_id,model_id,answer,score and optional reference")
        answer = answers.pop()
        ref = references.pop() if references else "reference"
        for row in rows:
            if None in row or None in row.values() or row["score"] not in ("0", "1"):
                raise ValueError(f"invalid row at line {rows.line_num}")
            audit.add(
                row["item_id"],
                row["model_id"],
                row[answer],
                int(row["score"]),
                row.get(ref),
            )
    return audit
