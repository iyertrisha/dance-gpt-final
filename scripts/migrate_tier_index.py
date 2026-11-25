#!/usr/bin/env python3
"""
Rewrite the LanceDB chunks table with tier and curriculum metadata columns.

Keeps only rows whose level is Preliminary, Junior, Intermediate, or Senior.
Prints dropped General / blank / unknown counts grouped by doc_id.
The previous table is copied to chunks_backup_pre_curriculum (or a timestamped
chunks_backup_* table on later runs) before it is replaced.
Does not delete Postgres documents.

Usage (from repo root):
    python scripts/migrate_tier_index.py [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "ai"))

import pyarrow as pa  # noqa: E402

from curriculum import (  # noqa: E402
    COGNITIVE_TO_RANK,
    DEFAULT_COGNITIVE,
    canonical_cognitive,
    infer_cognitive_demand,
    infer_subtopic,
    topic_parent,
)
from lancedb_client import CHUNKS_SCHEMA, LanceDBClient, _resolve_lancedb_path  # noqa: E402
from tiers import InvalidTierError, canonical_level, validate_level  # noqa: E402

BACKUP_TABLE = "chunks_backup_pre_curriculum"


def _read_rows(table) -> list[dict]:
    try:
        return table.to_arrow().to_pylist()
    except Exception:
        return table.to_pandas().to_dict(orient="records")


def _migrate_row(raw: dict) -> dict:
    level = canonical_level(str(raw.get("level") or ""))
    tier = validate_level(level)
    text = raw.get("text", "") or ""
    topic = raw.get("topic", "") or ""
    try:
        demand = canonical_cognitive(str(raw.get("cognitive_demand") or infer_cognitive_demand(text)))
    except Exception:
        demand = DEFAULT_COGNITIVE
    return {
        "id": raw.get("id", ""),
        "doc_id": raw.get("doc_id", ""),
        "page_num": int(raw.get("page_num", 0) or 0),
        "text": text,
        "vector": [float(x) for x in raw["vector"]],
        "level": level,
        "topic": topic,
        "tier": int(tier),
        "subtopic": raw.get("subtopic") or infer_subtopic(text, topic),
        "syllabus_unit": raw.get("syllabus_unit") or topic_parent(topic) or topic,
        "difficulty": raw.get("difficulty") or level,
        "source": raw.get("source", "") or "",
        "cognitive_demand": demand,
        "cognitive_rank": COGNITIVE_TO_RANK[demand],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Report what would change without writing.")
    args = parser.parse_args()

    resolved = _resolve_lancedb_path(os.getenv("LANCEDB_PATH"))
    Path(resolved).mkdir(parents=True, exist_ok=True)
    import lancedb

    db = lancedb.connect(resolved)
    names = set(db.table_names())
    if "chunks" not in names:
        print("No chunks table found. Creating empty curriculum schema.")
        if not args.dry_run:
            db.create_table("chunks", schema=CHUNKS_SCHEMA)
            LanceDBClient(path=resolved).ensure_fts_index()
        return

    old = db.open_table("chunks")
    rows = _read_rows(old)
    kept: list[dict] = []
    dropped: Counter[str] = Counter()
    dropped_by_doc: Counter[str] = Counter()

    for raw in rows:
        try:
            kept.append(_migrate_row(raw))
        except InvalidTierError:
            label = str(raw.get("level") or "").strip() or "<blank>"
            dropped[label] += 1
            dropped_by_doc[str(raw.get("doc_id") or "<unknown>")] += 1

    new_data = pa.Table.from_pylist(kept, schema=CHUNKS_SCHEMA)

    print(f"Read {len(rows)} chunk(s); keeping {len(kept)} with a canonical exam tier.")
    print("Kept by tier:", dict(sorted(Counter(r["tier"] for r in kept).items())))
    print("Kept by cognitive demand:", dict(Counter(r["cognitive_demand"] for r in kept)))
    print(f"Dropped {sum(dropped.values())} chunk(s):")
    for label, n in sorted(dropped.items(), key=lambda x: (-x[1], x[0])):
        print(f"  level={label}: {n}")
    if dropped_by_doc:
        print("Dropped by doc_id:")
        for doc_id, n in sorted(dropped_by_doc.items(), key=lambda x: (-x[1], x[0])):
            print(f"  {doc_id}: {n}")

    if args.dry_run:
        print("Dry run: no tables were written.")
        return

    # Never overwrite the first backup: it is the only copy of pre-migration rows.
    backup = BACKUP_TABLE
    if backup in names:
        backup = f"chunks_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    db.create_table(backup, data=old.to_arrow())
    print(f"Backed up the previous table to '{backup}' ({len(rows)} rows).")

    db.drop_table("chunks")
    db.create_table("chunks", data=new_data, schema=CHUNKS_SCHEMA)
    LanceDBClient(path=resolved).ensure_fts_index()

    print("Postgres documents were not deleted. Re-ingest dropped docs after adding a level override.")


if __name__ == "__main__":
    main()
