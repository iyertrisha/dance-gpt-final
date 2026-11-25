"""Canonical exam-tier contract for ingestion, retrieval, and leakage checks."""

from typing import List, Optional

LEVEL_ORDER: List[str] = ["Preliminary", "Junior", "Intermediate", "Senior"]
LEVEL_TO_TIER = {name: i + 1 for i, name in enumerate(LEVEL_ORDER)}
TIER_TO_LEVEL = {i + 1: name for i, name in enumerate(LEVEL_ORDER)}


class InvalidTierError(ValueError):
    pass


def canonical_level(name: str) -> str:
    raw = (name or "").strip()
    for level in LEVEL_ORDER:
        if raw.lower() == level.lower():
            return level
    raise InvalidTierError(
        f"Invalid exam level {name!r}. Use one of: {', '.join(LEVEL_ORDER)}."
    )


def validate_level(name: str) -> int:
    """Return integer tier 1–4. General, blank, and unknown names are invalid."""
    return LEVEL_TO_TIER[canonical_level(name)]


def parse_student_level(name: Optional[str]) -> Optional[int]:
    try:
        return validate_level(name or "")
    except InvalidTierError:
        return None


def levels_above(student_tier: int) -> List[str]:
    return [name for name, tier in LEVEL_TO_TIER.items() if tier > student_tier]


def is_above(chunk_tier: Optional[object], student_tier: int) -> bool:
    """True when the chunk is above the student or its tier is missing/invalid."""
    if chunk_tier is None:
        return True
    try:
        return int(chunk_tier) > int(student_tier)
    except (TypeError, ValueError):
        return True


def exact_predicate(student_tier: int) -> str:
    return f"tier = {int(student_tier)}"


def ceiling_predicate(student_tier: int) -> str:
    return f"tier <= {int(student_tier)}"
