"""Curriculum gate, adjacent relaxation, and metrics. No BGE or Groq."""

import sys
from pathlib import Path

import pytest

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from curriculum import (  # noqa: E402
    InvalidCurriculumError,
    adjacent_tiers,
    canonical_topic,
    cognitive_gate_ceiling,
    curriculum_predicate,
    earlier_tiers,
    infer_cognitive_demand,
    infer_subtopic,
    infer_topic_from_text,
    permitted_tiers,
    validate_cognitive,
)
from lancedb_client import LanceDBClient, reciprocal_rank_fusion  # noqa: E402
from metrics import (  # noqa: E402
    curriculum_boundary_violation_rate,
    level_appropriate_retrieval_precision,
)
from rag import _dedupe_chunks_by_id, judge_curriculum_evidence  # noqa: E402
from tiers import validate_level  # noqa: E402

VECTOR_DIM = 1024


class FakeCompletions:
    def __init__(self, sequence):
        self.sequence = list(sequence)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.sequence.pop(0)
        msg = type("Msg", (), {"content": content})()
        choice = type("Choice", (), {"message": msg})()
        return type("Resp", (), {"choices": [choice]})()


class FakeClient:
    def __init__(self, sequence):
        self.chat = type("Chat", (), {"completions": FakeCompletions(sequence)})()


def _vec(seed: int) -> list[float]:
    return [float((seed + i) % 17) / 17.0 for i in range(VECTOR_DIM)]


def _chunk(cid: str, level: str, text: str, seed: int, demand: str = "explanation") -> dict:
    return {
        "id": cid,
        "doc_id": "doc-1",
        "page_num": 1,
        "text": text,
        "vector": _vec(seed),
        "level": level,
        "topic": "Tala",
        "tier": validate_level(level),
        "subtopic": "Chatusra",
        "syllabus_unit": "Theory",
        "difficulty": level,
        "source": "test",
        "cognitive_demand": demand,
    }


def test_cognitive_contract_and_adjacent_set():
    assert validate_cognitive("recall") == 1
    assert validate_cognitive(None) == 2
    with pytest.raises(InvalidCurriculumError):
        validate_cognitive("telepathy", required=True)
    assert adjacent_tiers(2) == {1, 2, 3}
    assert earlier_tiers(1) == set()
    assert earlier_tiers(4) == {1, 2, 3}
    assert permitted_tiers(2, relaxed=False) == {2}
    assert "tier IN (1, 2, 3)" in curriculum_predicate(4, earlier=True)
    assert "tier = 4" not in curriculum_predicate(4, earlier=True)
    assert "tier = 2" in curriculum_predicate(2, relaxed=False, cognitive_rank=2, topic="Tala")
    assert "cognitive_rank <= 2" in curriculum_predicate(2, cognitive_rank=2)


def test_infer_demand_cues():
    assert infer_cognitive_demand("Define tala") == "recall"
    assert infer_cognitive_demand("Compare tandava and lasya") == "analysis"


def test_upsert_rejects_bad_demand(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    with pytest.raises(InvalidCurriculumError):
        client.upsert_chunks([_chunk("bad", "Junior", "x", 1, demand="telepathy")])


def test_junior_strict_excludes_non_junior(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("p1", "Preliminary", "basic tala counts", 1),
        _chunk("j1", "Junior", "junior chatusra tala", 2),
        _chunk("i1", "Intermediate", "madhyama jatis", 3),
        _chunk("s1", "Senior", "visharad varnam", 4),
    ])
    rows = client.query(
        vector=_vec(2),
        level="Junior",
        retrieve_k=10,
        level_mode="strict",
        hybrid_rrf=False,
        question_text="chatusra tala",
        gate_topic="Tala",
        gate_cognitive_rank=5,
    )
    ids = {r["id"] for r in rows}
    assert "j1" in ids
    assert ids.isdisjoint({"p1", "i1", "s1"})
    assert curriculum_boundary_violation_rate(rows, 2, allowed_adjacent=False) == 0
    assert level_appropriate_retrieval_precision(rows, 2) == 1.0


def test_adjacent_can_include_intermediate_not_senior(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    client.upsert_chunks([
        _chunk("j1", "Junior", "junior tala", 2),
        _chunk("i1", "Intermediate", "intermediate tala", 3),
        _chunk("s1", "Senior", "senior tala", 4),
    ])
    rows = client.query(
        vector=_vec(3),
        level="Junior",
        retrieve_k=10,
        level_mode="adjacent",
        hybrid_rrf=False,
        question_text="tala",
        gate_cognitive_rank=5,
    )
    ids = {r["id"] for r in rows}
    assert "s1" not in ids
    assert ids <= {"j1", "i1"}
    assert curriculum_boundary_violation_rate(rows, 2, allowed_adjacent=True) == 0


def test_judge_advanced_when_only_above_level_evidence():
    rows = [{"id": "i1", "tier": 3, "text": "intermediate tala"}]
    grade, _ = judge_curriculum_evidence(
        client=None,  # type: ignore[arg-type]
        question="tala",
        chunks=rows,
        level="Junior",
        student_tier=2,
    )
    assert grade == "ADVANCED"


def test_judge_ignores_above_level_rows_when_in_level_evidence_exists():
    rows = [
        {"id": "j1", "tier": 2, "text": "junior tala"},
        {"id": "i1", "tier": 3, "text": "intermediate tala"},
    ]
    client = FakeClient(['{"grade":"ALIGNED","relevance":"yes","level":"ok","topic":"ok","demand":"ok"}'])
    grade, _ = judge_curriculum_evidence(
        client, question="tala", chunks=rows, level="Junior", student_tier=2
    )
    assert grade == "ALIGNED"
    prompt = client.chat.completions.calls[0]["messages"][-1]["content"]
    assert "junior tala" in prompt
    assert "intermediate tala" not in prompt


def test_dedupe_drops_same_text_under_different_ids():
    rows = [
        {"id": "a", "text": "Chatushra  jaathi - 4"},
        {"id": "b", "text": "chatushra jaathi - 4"},
        {"id": "a", "text": "other"},
        {"id": "c", "text": "tisra jaathi - 3"},
    ]
    assert [r["id"] for r in _dedupe_chunks_by_id(rows)] == ["a", "c"]


def test_judge_irrelevant_on_empty_evidence():
    grade, _ = judge_curriculum_evidence(
        client=None,  # type: ignore[arg-type]
        question="tala",
        chunks=[],
        level="Junior",
        student_tier=2,
    )
    assert grade == "IRRELEVANT"


def test_canonical_topic_and_ungated_topics():
    assert canonical_topic("tala") == ("Tala", "")
    assert canonical_topic("Chatusra") == ("Tala", "Chatusra")
    assert canonical_topic("General") == ("", "")
    assert canonical_topic("made-up topic") == ("", "")
    assert infer_topic_from_text("What is chatusra tala?") == "Tala"
    assert canonical_topic("chatushra") == ("Tala", "Chatusra")
    assert infer_subtopic("the alaripu is performed first", "Dance Items") == "Alarippu"
    assert infer_subtopic("asamyukta hastas", "Mudras") == "Asamyuta"
    assert infer_subtopic("samyukta hastas", "Mudras") == "Samyuta"
    assert infer_subtopic("natya\nshastra", "Treatises") == "Natya Shastra"
    assert infer_subtopic("jatiswaram is pure dance", "Dance Items") == "Jatiswaram"
    assert infer_subtopic("chatushra jathi has four beats; chatushra nadai", "General") == "Chatusra"
    assert infer_subtopic("alaripu", "Mudras") == ""


def test_topic_gate_admits_sibling_subtopics():
    pred = curriculum_predicate(2, cognitive_rank=2, topic="Tala", subtopic="Chatusra")
    assert pred == (
        "tier = 2 AND cognitive_rank <= 2 AND "
        "(topic IN ('Chatusra', 'Tala', 'Theory') OR "
        "subtopic IN ('Chatusra', 'Tala', 'Theory', 'Angas', 'Jatis'))"
    )


def test_cognitive_ceiling_never_below_explanation():
    assert cognitive_gate_ceiling(1) == 2
    assert cognitive_gate_ceiling(4) == 4
    assert infer_cognitive_demand("What is chatusra tala?") == "recall"
    assert infer_cognitive_demand("Interpret the rasa sutra") == "advanced_interpretation"
    assert infer_cognitive_demand("Who is the guru?") == "recall"


def test_two_stage_drops_topic_before_relaxing_tier(tmp_path):
    client = LanceDBClient(path=str(tmp_path / "lancedb"))
    other = _chunk("j2", "Junior", "junior mudra hand gestures", 5)
    other["topic"], other["subtopic"] = "Mudras", ""
    client.upsert_chunks([
        _chunk("j1", "Junior", "junior tala", 2),
        other,
        _chunk("i1", "Intermediate", "intermediate tala", 3),
    ])
    rows, used_adjacent = client.query_two_stage(
        vector=_vec(5),
        level="Junior",
        retrieve_k=10,
        hybrid_rrf=False,
        rrf_k=60,
        question_text="mudra",
        min_rows=2,
        gate_topic="Mudras",
        gate_cognitive_rank=5,
        allow_adjacent=False,
    )
    assert not used_adjacent
    assert {r["id"] for r in rows} == {"j1", "j2"}
    assert len(client.last_predicates) == 2
    assert "topic IN ('Mudras', 'Abhinaya')" in client.last_predicates[0]
    assert "topic" not in client.last_predicates[1]


def test_rrf_cannot_reintroduce_dropped_ids():
    dense = ["j1"]
    lexical = ["s1", "j1"]
    fused = reciprocal_rank_fusion([dense, [i for i in lexical if i in set(dense)]], k=60)
    assert "s1" not in fused


def test_cbvr_zero_on_fixture():
    rows = [{"tier": 2}, {"tier": 2}]
    assert curriculum_boundary_violation_rate(rows, 2) == 0
    assert level_appropriate_retrieval_precision(rows, 2) == 1
