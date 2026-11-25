#!/usr/bin/env python3
"""
Runtime sample queries for the curriculum gate and answer verifier.

Runs each case through query_rag_detailed and prints the gate, judge steps,
critic verdict, CBVR, and level-appropriate precision. Exits 1 when any case
errors or retrieves evidence outside its permitted tiers.

Usage (from repo root, with ai venv and GEMINI_API_KEY):
    python scripts/sample_curriculum_query.py
    SAMPLE_QUESTION="What is a varnam?" SAMPLE_LEVEL=Junior python scripts/sample_curriculum_query.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv()

sys.path.insert(0, str(PROJECT_ROOT / "ai"))

from curriculum import adjacent_tiers  # noqa: E402
from lancedb_client import LanceDBClient  # noqa: E402
from metrics import curriculum_boundary_violation_rate, level_appropriate_retrieval_precision  # noqa: E402
from rag import query_rag_detailed  # noqa: E402

DEFAULT_CASES = [
    ("What is chatusra tala?", "Junior"),
    ("Explain the structure of a varnam.", "Senior"),
    ("What are asamyuta hastas?", "Preliminary"),
    ("Who won the football world cup in 2022?", "Junior"),
]


def _permitted(student_tier: int, simplified: bool) -> set[int]:
    adjacent = adjacent_tiers(student_tier)
    if simplified:
        return adjacent
    return {t for t in adjacent if t <= student_tier}


def run_case(question: str, level: str) -> bool:
    print("=" * 72)
    print(f"Question: {question}")
    print(f"Level: {level}")
    answer, trace = query_rag_detailed(question, level)
    if trace.get("error"):
        print("Error:", trace["error"])
        return False
    student_tier = int(trace["student_tier"])
    simplified = trace.get("judge") == "ALIGNED_SIMPLIFIED"
    retrieved = trace.get("retrieved") or []
    print("Rewrite:", trace.get("rewrite"))
    print("Gate predicates tried:")
    for pred in trace.get("gate_predicates") or []:
        print("  ", pred)
    print("Judge steps:", trace.get("judge_steps"), "->", trace.get("judge"))
    print("Judge reasons:", trace.get("reasons"))
    print("Retrieved:")
    for row in retrieved:
        print("  ", row)
    print("Critic:", trace.get("critic"))
    cbvr = curriculum_boundary_violation_rate(
        retrieved, student_tier, permitted=_permitted(student_tier, simplified)
    )
    print("CBVR:", cbvr)
    print("Level-appropriate precision:", level_appropriate_retrieval_precision(retrieved, student_tier))
    print("Answer:\n", answer)
    return cbvr == 0


def main() -> int:
    if not os.environ.get("GEMINI_API_KEY"):
        print("SKIP: GEMINI_API_KEY is not set. Compile-time tests still cover the gate.")
        return 0
    try:
        client = LanceDBClient()
    except RuntimeError as e:
        print(f"SKIP: {e}")
        return 0
    if client.count() == 0:
        print("SKIP: LanceDB chunks table is empty. Ingest syllabus first.")
        return 0

    if os.environ.get("SAMPLE_QUESTION"):
        cases = [(os.environ["SAMPLE_QUESTION"], os.environ.get("SAMPLE_LEVEL", "Junior"))]
    else:
        cases = DEFAULT_CASES
    results = [run_case(q, lvl) for q, lvl in cases]
    print("=" * 72)
    print(f"{sum(results)}/{len(results)} case(s) passed the curriculum boundary check.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
