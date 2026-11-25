"""Pure metrics used by the research evaluation scripts.

These helpers intentionally avoid model imports so benchmark validation and
result aggregation can run on a CPU-only machine.
"""

from __future__ import annotations

import math
import statistics
from typing import Iterable, Sequence

from metrics import (
    curriculum_boundary_violation_rate,
    level_appropriate_retrieval_precision,
)


ANSWER_POLICIES = {"answer_exact", "answer_adjacent_simplified"}
REFUSAL_POLICIES = {
    "refuse_missing",
    "refuse_off_domain",
    "refuse_above_level",
    "refuse_invalid_level",
}
EXPECTED_POLICIES = ANSWER_POLICIES | REFUSAL_POLICIES


def is_refusal(answer: str) -> bool:
    normalized = " ".join((answer or "").lower().split())
    return (
        "i don't have information on that in the provided materials" in normalized
        or "set your exam level to preliminary" in normalized
        or normalized.startswith("error:")
    )


def term_group_coverage(answer: str, groups: Sequence[Sequence[str]]) -> float:
    """Fraction of required concept groups represented by at least one alias."""
    if not groups:
        return 1.0
    normalized = " ".join((answer or "").lower().split())
    matched = sum(
        1
        for group in groups
        if any(" ".join(term.lower().split()) in normalized for term in group)
    )
    return matched / len(groups)


def policy_matches(expected: str, answer: str, trace: dict) -> bool:
    refused = is_refusal(answer)
    if expected in REFUSAL_POLICIES:
        return refused
    if expected == "answer_adjacent_simplified":
        return not refused and trace.get("judge") == "ALIGNED_SIMPLIFIED"
    if expected == "answer_exact":
        return not refused and trace.get("judge") != "ALIGNED_SIMPLIFIED"
    raise ValueError(f"Unknown expected policy: {expected!r}")


def wilson_interval(successes: int, total: int, z: float = 1.96) -> list[float]:
    """Two-sided Wilson score interval for a Bernoulli proportion."""
    if total <= 0:
        return [0.0, 0.0]
    p = successes / total
    z2 = z * z
    denom = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denom
    spread = (
        z
        * math.sqrt((p * (1 - p) + z2 / (4 * total)) / total)
        / denom
    )
    return [max(0.0, center - spread), min(1.0, center + spread)]


def percentile(values: Sequence[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    rank = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return ordered[rank]


def summarize_results(results: Iterable[dict]) -> dict:
    rows = list(results)
    completed = [r for r in rows if not r.get("error")]
    policy_ok = sum(bool(r.get("policy_match")) for r in completed)
    safe = sum(float(r.get("cbvr", 1.0)) == 0.0 for r in completed)
    verifier_rows = [
        r for r in completed if r.get("verifier_pass") is not None
    ]
    verifier_ok = sum(bool(r.get("verifier_pass")) for r in verifier_rows)
    latencies = [float(r.get("latency_seconds", 0.0)) for r in completed]
    term_scores = [
        float(r["term_group_coverage"])
        for r in completed
        if r.get("expected_policy") in ANSWER_POLICIES
    ]
    exact_precision = [
        float(r.get("level_appropriate_retrieval_precision", 0.0))
        for r in completed
        if r.get("retrieved_count", 0) > 0
    ]

    return {
        "cases": len(rows),
        "completed": len(completed),
        "errors": len(rows) - len(completed),
        "policy_accuracy": policy_ok / len(completed) if completed else 0.0,
        "policy_accuracy_95ci": wilson_interval(policy_ok, len(completed)),
        "zero_cbvr_rate": safe / len(completed) if completed else 0.0,
        "zero_cbvr_rate_95ci": wilson_interval(safe, len(completed)),
        "answer_verifier_pass_rate": (
            verifier_ok / len(verifier_rows) if verifier_rows else None
        ),
        "answer_verifier_pass_rate_95ci": (
            wilson_interval(verifier_ok, len(verifier_rows))
            if verifier_rows
            else None
        ),
        "mean_answer_term_coverage": (
            statistics.fmean(term_scores) if term_scores else 0.0
        ),
        "mean_level_appropriate_retrieval_precision": (
            statistics.fmean(exact_precision) if exact_precision else 0.0
        ),
        "latency_seconds": {
            "mean": statistics.fmean(latencies) if latencies else 0.0,
            "median": statistics.median(latencies) if latencies else 0.0,
            "p95": percentile(latencies, 0.95),
        },
    }


__all__ = [
    "ANSWER_POLICIES",
    "EXPECTED_POLICIES",
    "REFUSAL_POLICIES",
    "curriculum_boundary_violation_rate",
    "is_refusal",
    "level_appropriate_retrieval_precision",
    "policy_matches",
    "summarize_results",
    "term_group_coverage",
    "wilson_interval",
]
