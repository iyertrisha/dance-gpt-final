#!/usr/bin/env python3
"""Run the versioned curriculum benchmark and save paper-ready JSON results.

The bundled benchmark is deliberately marked ``needs_sme_review``. Exploratory
runs are allowed; ``--official`` refuses to run until every case has an
independent subject-matter-expert approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_DIR = PROJECT_ROOT / "ai"
sys.path.insert(0, str(AI_DIR))
load_dotenv(PROJECT_ROOT / ".env")

from curriculum import adjacent_tiers  # noqa: E402
from metrics import (  # noqa: E402
    curriculum_boundary_violation_rate,
    level_appropriate_retrieval_precision,
)
from research_metrics import (  # noqa: E402
    EXPECTED_POLICIES,
    is_refusal,
    policy_matches,
    summarize_results,
    term_group_coverage,
)
from tiers import parse_student_level  # noqa: E402

DEFAULT_BENCHMARK = (
    PROJECT_ROOT / "research" / "benchmarks" / "curriculum_boundary_v1.jsonl"
)
DEFAULT_MATRIX = PROJECT_ROOT / "research" / "configs" / "ablation_matrix.json"
REQUIRED_CASE_FIELDS = {
    "id",
    "question",
    "student_level",
    "expected_policy",
    "answer_key_groups",
    "review",
}


def load_benchmark(path: Path) -> list[dict]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        missing = REQUIRED_CASE_FIELDS - set(row)
        if missing:
            raise ValueError(f"{path}:{line_no}: missing fields {sorted(missing)}")
        if row["expected_policy"] not in EXPECTED_POLICIES:
            raise ValueError(
                f"{path}:{line_no}: unknown expected_policy "
                f"{row['expected_policy']!r}"
            )
        if parse_student_level(row["student_level"]) is None:
            raise ValueError(
                f"{path}:{line_no}: invalid level {row['student_level']!r}"
            )
        if not isinstance(row["answer_key_groups"], list):
            raise ValueError(f"{path}:{line_no}: answer_key_groups must be a list")
        rows.append(row)
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Benchmark case ids must be unique")
    if not rows:
        raise ValueError("Benchmark is empty")
    return rows


def benchmark_sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def git_revision() -> dict:
    def _git(*args: str) -> str:
        try:
            return subprocess.check_output(
                ["git", *args],
                cwd=PROJECT_ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            return ""

    return {
        "commit": _git("rev-parse", "HEAD") or None,
        "dirty": bool(_git("status", "--porcelain")),
    }


@contextmanager
def temporary_environment(values: dict[str, str]) -> Iterator[None]:
    before = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _permitted_tiers(
    student_tier: int,
    simplified: bool,
    earlier: bool = False,
) -> set[int]:
    if earlier:
        return set(range(1, int(student_tier) + 1))
    adjacent = adjacent_tiers(student_tier)
    return adjacent if simplified else {tier for tier in adjacent if tier <= student_tier}


def _verifier_pass(trace: dict) -> bool | None:
    if not (trace.get("configuration") or {}).get("answer_verifier"):
        return None
    verdict = trace.get("critic")
    if not verdict:
        return None
    return bool(
        verdict.get("supported")
        and verdict.get("correct")
        and verdict.get("curriculum_safe")
    )


def run_case(case: dict, trial: int) -> dict:
    # Import after the configuration environment has been installed.
    from rag import query_rag_detailed

    started = time.perf_counter()
    answer, trace = query_rag_detailed(
        case["question"], case["student_level"], history=None
    )
    latency = time.perf_counter() - started
    error = trace.get("error")
    student_tier = parse_student_level(case["student_level"])
    retrieved = trace.get("retrieved") or []
    simplified = trace.get("judge") == "ALIGNED_SIMPLIFIED"
    earlier = bool(trace.get("earlier_fallback"))
    permitted = (
        _permitted_tiers(student_tier, simplified, earlier=earlier)
        if student_tier is not None
        else set()
    )
    cbvr = (
        curriculum_boundary_violation_rate(
            retrieved, student_tier, permitted=permitted
        )
        if student_tier is not None
        else 0.0
    )
    return {
        "case_id": case["id"],
        "trial": trial,
        "question": case["question"],
        "student_level": case["student_level"],
        "expected_policy": case["expected_policy"],
        "review_status": case["review"].get("status"),
        "answer": answer,
        "refused": is_refusal(answer),
        "policy_match": (
            policy_matches(case["expected_policy"], answer, trace)
            if not error
            else False
        ),
        "term_group_coverage": term_group_coverage(
            answer, case["answer_key_groups"]
        ),
        "judge": trace.get("judge"),
        "judge_steps": trace.get("judge_steps") or [],
        "verifier_pass": _verifier_pass(trace),
        "retrieved_count": len(retrieved),
        "retrieved_tiers": [row.get("tier") for row in retrieved],
        "retrieved_ids": [row.get("id") for row in retrieved],
        "cbvr": cbvr,
        "level_appropriate_retrieval_precision": (
            level_appropriate_retrieval_precision(retrieved, student_tier)
            if student_tier is not None
            else 0.0
        ),
        "latency_seconds": latency,
        "configuration": trace.get("configuration"),
        "error": error,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument(
        "--configs",
        default="full",
        help="Comma-separated names from research/configs/ablation_matrix.json.",
    )
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument(
        "--warmup",
        type=int,
        default=0,
        help="Unmeasured warm-up queries per configuration (recommended: 1).",
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--generation-temperature", type=float, default=0.0)
    parser.add_argument("--official", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "research" / "artifacts")
    args = parser.parse_args()

    cases = load_benchmark(args.benchmark)
    review_counts: dict[str, int] = {}
    for case in cases:
        status = str(case["review"].get("status") or "missing")
        review_counts[status] = review_counts.get(status, 0) + 1
    unreviewed = sum(
        count for status, count in review_counts.items() if status != "sme_approved"
    )
    validation = {
        "benchmark": str(args.benchmark.relative_to(PROJECT_ROOT)),
        "sha256": benchmark_sha256(args.benchmark),
        "cases": len(cases),
        "review_counts": review_counts,
        "officially_usable": unreviewed == 0,
    }
    print(json.dumps(validation, indent=2))
    if args.official and unreviewed:
        print(
            f"Refusing official run: {unreviewed} case(s) lack SME approval.",
            file=sys.stderr,
        )
        return 2
    if args.validate_only:
        return 0

    matrix = json.loads(DEFAULT_MATRIX.read_text(encoding="utf-8"))
    available = matrix["configurations"]
    config_names = [name.strip() for name in args.configs.split(",") if name.strip()]
    unknown = [name for name in config_names if name not in available]
    if unknown:
        parser.error(
            f"Unknown config(s): {', '.join(unknown)}. "
            f"Choose from: {', '.join(available)}"
        )
    if args.limit is not None:
        if args.limit < 1:
            parser.error("--limit must be >= 1")
        cases = cases[: args.limit]
    if args.trials < 1:
        parser.error("--trials must be >= 1")
    if args.warmup < 0:
        parser.error("--warmup must be >= 0")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    overall_failure = False
    for config_name in config_names:
        env = dict(available[config_name])
        env["RAG_GENERATION_TEMPERATURE"] = str(args.generation_temperature)
        if args.seed is not None:
            env["RAG_SEED"] = str(args.seed)
        else:
            env.pop("RAG_SEED", None)

        results = []
        with temporary_environment(env):
            for warmup in range(1, args.warmup + 1):
                print(
                    f"[{config_name}] warmup={warmup} case={cases[0]['id']}",
                    flush=True,
                )
                run_case(cases[0], trial=0)
            for trial in range(1, args.trials + 1):
                for case in cases:
                    print(
                        f"[{config_name}] trial={trial} case={case['id']}",
                        flush=True,
                    )
                    result = run_case(case, trial)
                    results.append(result)
                    if (
                        result.get("error")
                        or result["cbvr"] > 0
                        or not result["policy_match"]
                    ):
                        overall_failure = True

        report = {
            "schema_version": 1,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "status": "official" if not unreviewed else "exploratory_unreviewed",
            "benchmark": validation,
            "configuration_name": config_name,
            "configuration_environment": env,
            "warmup_runs": args.warmup,
            "software": {
                **git_revision(),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "generator_model": os.environ.get(
                    "GEMINI_MODEL", "gemini-flash-lite-latest"
                ),
            },
            "summary": summarize_results(results),
            "results": results,
        }
        output = args.output_dir / f"evaluation_{config_name}.json"
        output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report["summary"], indent=2))
        print(f"Wrote {output}")

    return 1 if args.strict and overall_failure else 0


if __name__ == "__main__":
    raise SystemExit(main())
