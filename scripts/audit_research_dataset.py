#!/usr/bin/env python3
"""Produce a text-free, paper-facing audit of the live LanceDB corpus.

The report contains counts, completeness, duplicate statistics, a corpus
fingerprint, and optional PostgreSQL linkage. It never writes chunk text or
credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "ai"))
load_dotenv(PROJECT_ROOT / ".env")

from lancedb_client import LanceDBClient, VECTOR_DIM  # noqa: E402

REQUIRED_FIELDS = (
    "id",
    "doc_id",
    "page_num",
    "text",
    "vector",
    "level",
    "topic",
    "tier",
    "subtopic",
    "syllabus_unit",
    "difficulty",
    "source",
    "cognitive_demand",
    "cognitive_rank",
)


def _normalized_text(value: Any) -> str:
    return " ".join(str(value or "").split()).lower()


def _counter(rows: list[dict], field: str) -> dict[str, int]:
    counts = Counter(str(row.get(field) or "<missing>") for row in rows)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _fingerprint(rows: list[dict]) -> str:
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda item: str(item.get("id") or "")):
        text_hash = hashlib.sha256(
            _normalized_text(row.get("text")).encode("utf-8")
        ).hexdigest()
        record = "|".join(
            [
                str(row.get("id") or ""),
                str(row.get("doc_id") or ""),
                str(row.get("tier") or ""),
                text_hash,
            ]
        )
        digest.update(record.encode("utf-8"))
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _postgres_linkage(lancedb_doc_ids: set[str]) -> dict:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        return {"available": False, "reason": "DATABASE_URL is not set"}
    try:
        import psycopg2

        with psycopg2.connect(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id::text, COALESCE(status, '<missing>') FROM documents")
                records = cur.fetchall()
    except Exception as exc:
        return {
            "available": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }

    pg_ids = {row[0] for row in records}
    linked = lancedb_doc_ids & pg_ids
    return {
        "available": True,
        "postgres_documents": len(pg_ids),
        "lancedb_documents": len(lancedb_doc_ids),
        "linked_documents": len(linked),
        "lancedb_link_rate": (
            len(linked) / len(lancedb_doc_ids) if lancedb_doc_ids else 0.0
        ),
        "status_counts": dict(Counter(row[1] for row in records)),
    }


def build_report() -> dict:
    client = LanceDBClient()
    rows = client.table.to_arrow().to_pylist()
    doc_ids = {str(row.get("doc_id") or "") for row in rows}
    doc_ids.discard("")

    text_groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        text_groups[_normalized_text(row.get("text"))].append(row)
    duplicate_groups = [
        group for text, group in text_groups.items() if text and len(group) > 1
    ]
    duplicate_rows = sum(len(group) - 1 for group in duplicate_groups)
    cross_tier_groups = sum(
        len({int(row.get("tier") or 0) for row in group}) > 1
        for group in duplicate_groups
    )

    completeness = {}
    for field in REQUIRED_FIELDS:
        present = sum(row.get(field) not in (None, "", []) for row in rows)
        completeness[field] = {
            "present": present,
            "missing": len(rows) - present,
            "rate": present / len(rows) if rows else 0.0,
        }

    invalid_vector_rows = sum(
        not isinstance(row.get("vector"), list)
        or len(row.get("vector") or []) != VECTOR_DIM
        for row in rows
    )
    broad_topic_rows = sum(
        str(row.get("topic") or "").lower() in {"general", "questionpaper"}
        for row in rows
    )
    linkage = _postgres_linkage(doc_ids)

    gates = {
        "all_rows_have_canonical_tier": all(
            int(row.get("tier") or 0) in {1, 2, 3, 4} for row in rows
        ),
        "all_vectors_match_schema": invalid_vector_rows == 0,
        "all_rows_have_source_provenance": completeness["source"]["missing"] == 0,
        "no_exact_text_duplicates": duplicate_rows == 0,
        "all_lancedb_docs_link_to_postgres": (
            linkage.get("available") is True
            and linkage.get("linked_documents") == linkage.get("lancedb_documents")
        ),
        "every_level_has_at_least_30_chunks": all(
            _counter(rows, "level").get(level, 0) >= 30
            for level in ("Preliminary", "Junior", "Intermediate", "Senior")
        ),
    }

    warnings = []
    if completeness["source"]["missing"]:
        warnings.append(
            "Source provenance is absent; page-level citations cannot be independently verified."
        )
    if duplicate_rows:
        warnings.append(
            "Exact duplicate text can inflate retrieval metrics and must be deduplicated before evaluation."
        )
    if broad_topic_rows:
        warnings.append(
            "Broad General/QuestionPaper labels limit topic-gate and per-topic analysis."
        )
    if not gates["all_lancedb_docs_link_to_postgres"]:
        warnings.append(
            "LanceDB doc_id values are not fully represented in PostgreSQL documents."
        )
    if not gates["every_level_has_at_least_30_chunks"]:
        warnings.append(
            "At least one exam level has fewer than 30 chunks; level comparisons are underpowered."
        )

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "corpus": {
            "fingerprint": _fingerprint(rows),
            "chunks": len(rows),
            "documents": len(doc_ids),
            "unique_normalized_texts": len(
                [text for text in text_groups if text]
            ),
            "duplicate_text_groups": len(duplicate_groups),
            "duplicate_rows": duplicate_rows,
            "cross_tier_duplicate_groups": cross_tier_groups,
            "invalid_vector_rows": invalid_vector_rows,
            "broad_topic_rows": broad_topic_rows,
            "broad_topic_rate": broad_topic_rows / len(rows) if rows else 0.0,
        },
        "distributions": {
            field: _counter(rows, field)
            for field in (
                "level",
                "tier",
                "topic",
                "subtopic",
                "syllabus_unit",
                "cognitive_demand",
            )
        },
        "field_completeness": completeness,
        "postgres_linkage": linkage,
        "quality_gates": gates,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "research" / "artifacts" / "dataset_audit.json",
    )
    parser.add_argument(
        "--fail-on-critical",
        action="store_true",
        help="Exit non-zero when any quality gate fails.",
    )
    args = parser.parse_args()

    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Wrote text-free audit to {args.output}")
    failed = [name for name, passed in report["quality_gates"].items() if not passed]
    if args.fail_on_critical and failed:
        print("Failed quality gates:", ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
