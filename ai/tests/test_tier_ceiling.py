"""Regression tests for the exam-tier ceiling. No BGE or Groq required."""

import sys
from pathlib import Path

import pytest

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from lancedb_client import LanceDBClient, reciprocal_rank_fusion  # noqa: E402
from tiers import (  # noqa: E402
    InvalidTierError,
    ceiling_predicate,
    exact_predicate,
    is_above,
    parse_student_level,
    validate_level,
)

VECTOR_DIM = 1024


def _vec(seed: int) -> list[float]:
    return [float((seed + i) % 17) / 17.0 for i in range(VECTOR_DIM)]


def _chunk(cid: str, level: str, text: str, seed: int) -> dict:
    from tiers import validate_level

    return {
        "id": cid,
        "doc_id": "doc-1",
        "page_num": 1,
        "text": text,
        "vector": _vec(seed),
        "level": level,
        "topic": "Tala",
        "tier": validate_level(level),
    }


def test_validate_level_accepts_ladder_and_rejects_general():
    assert validate_level("Preliminary") == 1
    assert validate_level("Junior") == 2
    assert validate_level("Intermediate") == 3
    assert validate_level("Senior") == 4
    with pytest.raises(InvalidTierError):
        validate_level("")
    with pytest.raises(InvalidTierError):
        validate_level("General")
    with pytest.raises(InvalidTierError):
        validate_level("visharad")
    assert parse_student_level("General") is None


def test_predicates():
    assert exact_predicate(2) == "tier = 2"
    assert ceiling_predicate(2) == "tier <= 2"
    assert is_above(3, 2) is True
    assert is_above(None, 2) is True
    assert is_above(2, 2) is False
    assert is_above(1, 2) is False


def test_upsert_rejects_untagged_chunks(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    with pytest.raises(InvalidTierError):
        client.upsert_chunks([
            {
                "id": "bad",
                "doc_id": "d",
                "page_num": 1,
                "text": "no tier",
                "vector": _vec(1),
                "level": "General",
                "topic": "Tala",
            }
        ])
    assert client.count() == 0
    client.upsert_chunks([_chunk("ok", "Junior", "adavu steps", 2)])
    assert client.count() == 1


def test_junior_ceiling_never_leaks_higher_tiers(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("p1", "Preliminary", "basic tala counts for beginners", 1),
        _chunk("j1", "Junior", "junior tala theory and adavus", 2),
        _chunk("i1", "Intermediate", "madhyama jatis and korvai", 3),
        _chunk("s1", "Senior", "visharad abhinaya and varnam structure", 4),
    ])
    query = _vec(2)
    exact = client.query(
        vector=query,
        level="Junior",
        retrieve_k=10,
        level_mode="strict",
        hybrid_rrf=False,
        question_text="tala theory",
    )
    exact_ids = {r["id"] for r in exact}
    assert "j1" in exact_ids
    assert exact_ids.isdisjoint({"i1", "s1", "p1"})

    adjacent = client.query(
        vector=query,
        level="Junior",
        retrieve_k=10,
        level_mode="adjacent",
        hybrid_rrf=True,
        question_text="tala theory",
    )
    adjacent_ids = {r["id"] for r in adjacent}
    assert adjacent_ids <= {"p1", "j1", "i1"}
    assert "s1" not in adjacent_ids
    for row in exact:
        assert not is_above(row.get("tier"), 2)


def test_two_stage_falls_downward_only(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("p1", "Preliminary", "foundational namaskaram", 1),
        _chunk("s1", "Senior", "advanced tillana composition", 9),
    ])
    rows, used_fallback = client.query_two_stage(
        vector=_vec(1),
        level="Junior",
        retrieve_k=8,
        hybrid_rrf=False,
        rrf_k=60,
        question_text="namaskaram",
        min_rows=3,
    )
    assert used_fallback is True
    ids = {r["id"] for r in rows}
    assert "p1" in ids
    assert "s1" not in ids
    assert all(not is_above(r.get("tier"), 2) for r in rows)


def test_senior_earlier_search_uses_lower_exams_only(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("p1", "Preliminary", "basic namaskaram for beginners", 1),
        _chunk("j1", "Junior", "alaripu is the opening nritta item", 2),
        _chunk("i1", "Intermediate", "intermediate margam notes", 3),
        _chunk("s1", "Senior", "visharad question paper mentions alaripu", 4),
    ])
    senior = client.query(
        vector=_vec(2),
        level="Senior",
        retrieve_k=10,
        level_mode="earlier",
        hybrid_rrf=False,
        question_text="what is an alaripu",
    )
    senior_ids = {r["id"] for r in senior}
    assert senior_ids == {"p1", "j1", "i1"}
    assert "s1" not in senior_ids
    assert all(not is_above(r.get("tier"), 4) for r in senior)
    assert all(int(r["tier"]) < 4 for r in senior)

    junior = client.query(
        vector=_vec(2),
        level="Junior",
        retrieve_k=10,
        level_mode="earlier",
        hybrid_rrf=False,
        question_text="what is an alaripu",
    )
    junior_ids = {r["id"] for r in junior}
    assert junior_ids == {"p1"}
    assert junior_ids.isdisjoint({"j1", "i1", "s1"})


def test_rrf_does_not_reintroduce_dropped_ids():
    dense = ["j1", "p1"]
    lexical = ["s1", "j1", "p1"]
    fused = reciprocal_rank_fusion([dense, [i for i in lexical if i in set(dense)]], k=60)
    assert "s1" not in fused
    assert set(fused) <= {"j1", "p1"}


def test_adversarial_boundary_zero_leakage_rate(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("j-tala", "Junior", "chatusra tala for junior exam", 2),
        _chunk("s-varnam", "Senior", "pada varnam abhinaya for visharad", 4),
    ])
    cases = [
        ("Junior", "explain pada varnam abhinaya", _vec(4)),
        ("Senior", "explain chatusra tala", _vec(2)),
    ]
    leaked = 0
    total = 0
    for level, question, vec in cases:
        student_tier = validate_level(level)
        rows = client.query(
            vector=vec,
            level=level,
            retrieve_k=8,
            level_mode="ceiling",
            hybrid_rrf=True,
            question_text=question,
        )
        for row in rows:
            total += 1
            if is_above(row.get("tier"), student_tier):
                leaked += 1
    rate = leaked / total if total else 0.0
    assert rate == 0
    assert total >= 1
