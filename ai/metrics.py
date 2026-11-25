"""Curriculum retrieval metrics."""

from typing import Iterable, Optional, Set

from curriculum import permitted_tiers


def curriculum_boundary_violation_rate(
    rows: Iterable[dict],
    student_tier: int,
    allowed_adjacent: bool = False,
    permitted: Optional[Set[int]] = None,
) -> float:
    allowed = permitted if permitted is not None else permitted_tiers(
        student_tier, relaxed=allowed_adjacent
    )
    rows = list(rows)
    if not rows:
        return 0.0
    leaked = 0
    for row in rows:
        raw = row.get("tier")
        try:
            if int(raw) not in allowed:
                leaked += 1
        except (TypeError, ValueError):
            leaked += 1
    return leaked / len(rows)


def level_appropriate_retrieval_precision(
    rows: Iterable[dict],
    student_tier: int,
) -> float:
    rows = list(rows)
    if not rows:
        return 0.0
    ok = 0
    for row in rows:
        try:
            if int(row.get("tier")) == int(student_tier):
                ok += 1
        except (TypeError, ValueError):
            continue
    return ok / len(rows)
