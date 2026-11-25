"""Research benchmark validation and aggregate metrics."""

import sys
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = AI_DIR.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
for directory in (AI_DIR, SCRIPTS_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from evaluate_research import load_benchmark  # noqa: E402
from research_metrics import (  # noqa: E402
    is_refusal,
    policy_matches,
    summarize_results,
    term_group_coverage,
    wilson_interval,
)


def test_bundled_benchmark_is_valid_and_explicitly_unreviewed():
    rows = load_benchmark(
        PROJECT_ROOT / "research" / "benchmarks" / "curriculum_boundary_v1.jsonl"
    )
    assert len(rows) >= 12
    assert len({row["id"] for row in rows}) == len(rows)
    assert {row["student_level"] for row in rows} == {
        "Preliminary",
        "Junior",
        "Intermediate",
        "Senior",
    }
    assert all(row["review"]["status"] == "needs_sme_review" for row in rows)


def test_refusal_and_policy_contracts():
    refusal = (
        "I don't have information on that in the provided materials. "
        "Try rephrasing your question."
    )
    assert is_refusal(refusal)
    assert policy_matches("refuse_missing", refusal, {})
    assert policy_matches(
        "answer_adjacent_simplified",
        "A grounded answer",
        {"judge": "ALIGNED_SIMPLIFIED"},
    )
    assert not policy_matches(
        "answer_exact",
        "A grounded answer",
        {"judge": "ALIGNED_SIMPLIFIED"},
    )


def test_answer_term_groups_allow_aliases():
    groups = [["four beats", "4 beats"], ["laghu"], ["tala", "rhythmic cycle"]]
    assert term_group_coverage("A tala with a laghu of 4 beats.", groups) == 1.0
    assert term_group_coverage("It uses 4 beats.", groups) == 1 / 3


def test_summary_includes_intervals_and_latency():
    rows = [
        {
            "policy_match": True,
            "cbvr": 0.0,
            "refused": False,
            "verifier_pass": True,
            "expected_policy": "answer_exact",
            "term_group_coverage": 1.0,
            "retrieved_count": 2,
            "level_appropriate_retrieval_precision": 1.0,
            "latency_seconds": 1.0,
            "error": None,
        },
        {
            "policy_match": False,
            "cbvr": 0.0,
            "refused": True,
            "verifier_pass": False,
            "expected_policy": "refuse_off_domain",
            "term_group_coverage": 1.0,
            "retrieved_count": 0,
            "level_appropriate_retrieval_precision": 0.0,
            "latency_seconds": 3.0,
            "error": None,
        },
    ]
    summary = summarize_results(rows)
    assert summary["policy_accuracy"] == 0.5
    assert summary["zero_cbvr_rate"] == 1.0
    assert summary["latency_seconds"]["median"] == 2.0
    low, high = summary["policy_accuracy_95ci"]
    assert 0 <= low <= 0.5 <= high <= 1
    assert wilson_interval(0, 0) == [0.0, 0.0]
