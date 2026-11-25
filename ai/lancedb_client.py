import math
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import lancedb
import pyarrow as pa

from curriculum import (
    InvalidCurriculumError,
    canonical_cognitive,
    curriculum_predicate,
    earlier_tiers,
    permitted_tiers,
    validate_cognitive,
)
from tiers import (
    InvalidTierError,
    canonical_level,
    parse_student_level,
    validate_level,
)

# Repo root (parent of ai/). Ingestion writes to data/lancedb here; the AI process
# must use the same path regardless of shell cwd (uvicorn is often started from ai/).
_REPO_ROOT = Path(__file__).resolve().parent.parent
_FTS_FALLBACK_LOGGED = False


def _default_lancedb_path() -> str:
    return str(_REPO_ROOT / "data" / "lancedb")


def _resolve_lancedb_path(path: Optional[str]) -> str:
    if not path:
        return _default_lancedb_path()
    p = Path(path).expanduser()
    if p.is_absolute():
        resolved = p
    else:
        resolved = (_REPO_ROOT / p).resolve()
    return str(resolved)


# Schema for the chunks table.
# BGE-M3 produces 1024-dim vectors.
VECTOR_DIM = 1024

CHUNKS_SCHEMA = pa.schema([
    pa.field("id", pa.utf8()),
    pa.field("doc_id", pa.utf8()),
    pa.field("page_num", pa.int32()),
    pa.field("text", pa.utf8()),
    pa.field("vector", pa.list_(pa.float32(), VECTOR_DIM)),
    pa.field("level", pa.utf8()),
    pa.field("topic", pa.utf8()),
    pa.field("tier", pa.int32()),
    pa.field("subtopic", pa.utf8()),
    pa.field("syllabus_unit", pa.utf8()),
    pa.field("difficulty", pa.utf8()),
    pa.field("source", pa.utf8()),
    pa.field("cognitive_demand", pa.utf8()),
    pa.field("cognitive_rank", pa.int32()),
])

# Exam ladder (kept for callers that imported LEVEL_ORDER from this module).
LEVEL_ORDER: List[str] = ["Preliminary", "Junior", "Intermediate", "Senior"]

MISSING_TIER_COLUMN_MSG = (
    "LanceDB chunks table is missing the integer 'tier' column. "
    "Run: python scripts/migrate_tier_index.py"
)
MISSING_CURRICULUM_COLUMN_MSG = (
    "LanceDB chunks table is missing curriculum columns (cognitive_rank). "
    "Run: python scripts/migrate_tier_index.py"
)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)


def _bm25_scores(query: str, documents: List[str]) -> List[float]:
    """BM25 scores for a query against a small corpus (candidate pool only)."""
    k1, b = 1.5, 0.75
    tokenized_corpus = [_tokenize(d) for d in documents]
    if not any(tokenized_corpus):
        return [0.0] * len(documents)
    doc_lens = [len(t) for t in tokenized_corpus]
    avgdl = sum(doc_lens) / len(doc_lens) if doc_lens else 0.0
    df: Dict[str, int] = {}
    for tokens in tokenized_corpus:
        seen = set(tokens)
        for t in seen:
            df[t] = df.get(t, 0) + 1
    n_docs = len(documents)
    idf = {
        t: math.log((n_docs - df[t] + 0.5) / (df[t] + 0.5) + 1.0)
        for t in df
    }
    q_tokens = _tokenize(query)
    scores: List[float] = []
    for tokens, dl in zip(tokenized_corpus, doc_lens):
        if not tokens or avgdl == 0:
            scores.append(0.0)
            continue
        tf: Dict[str, int] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        s = 0.0
        for qt in q_tokens:
            if qt not in tf:
                continue
            f = tf[qt]
            denom = f + k1 * (1 - b + b * dl / avgdl)
            s += idf.get(qt, 0.0) * (f * (k1 + 1)) / denom
        scores.append(s)
    return scores


def reciprocal_rank_fusion(
    ranked_id_lists: List[List[str]],
    k: int = 60,
    top_n: Optional[int] = None,
) -> List[str]:
    scores: Dict[str, float] = {}
    for ids in ranked_id_lists:
        for rank, cid in enumerate(ids):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    ordered = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    if top_n is not None:
        return ordered[:top_n]
    return ordered


def _schema_field_names(schema) -> List[str]:
    names = getattr(schema, "names", None)
    if names:
        return list(names)
    return [f.name for f in schema]


class LanceDBClient:
    def __init__(self, path: str = None):
        path = _resolve_lancedb_path(path or os.getenv("LANCEDB_PATH"))
        Path(path).mkdir(parents=True, exist_ok=True)
        self.db = lancedb.connect(path)
        self.last_predicates: List[str] = []
        self._ensure_table()

    def _ensure_table(self):
        if "chunks" not in self.db.table_names():
            self.table = self.db.create_table("chunks", schema=CHUNKS_SCHEMA)
        else:
            self.table = self.db.open_table("chunks")
            names = _schema_field_names(self.table.schema)
            if "tier" not in names:
                raise RuntimeError(MISSING_TIER_COLUMN_MSG)
            if "cognitive_rank" not in names:
                raise RuntimeError(MISSING_CURRICULUM_COLUMN_MSG)

    def ensure_fts_index(self) -> bool:
        try:
            self.table.create_fts_index("text", replace=True)
            return True
        except TypeError:
            try:
                self.table.create_fts_index("text")
                return True
            except Exception:
                return False
        except Exception:
            return False

    def upsert_chunks(self, chunks: List[dict]):
        if not chunks:
            return
        prepared: List[dict] = []
        for raw in chunks:
            try:
                level = canonical_level(str(raw.get("level") or ""))
                tier = validate_level(level)
            except InvalidTierError as e:
                raise InvalidTierError(
                    f"Refusing to index chunk {raw.get('id')!r}: {e}"
                ) from e
            demand_raw = raw.get("cognitive_demand")
            if demand_raw not in (None, ""):
                try:
                    demand = canonical_cognitive(str(demand_raw), required=True)
                    rank = validate_cognitive(demand, required=True)
                except InvalidCurriculumError as e:
                    raise InvalidCurriculumError(
                        f"Refusing to index chunk {raw.get('id')!r}: {e}"
                    ) from e
            else:
                demand = canonical_cognitive(None)
                rank = validate_cognitive(demand)
            prepared.append({
                "id": raw.get("id", ""),
                "doc_id": raw.get("doc_id", ""),
                "page_num": int(raw.get("page_num", 0) or 0),
                "text": raw.get("text", "") or "",
                "vector": raw["vector"],
                "level": level,
                "topic": raw.get("topic", "") or "",
                "tier": int(tier),
                "subtopic": raw.get("subtopic", "") or "",
                "syllabus_unit": raw.get("syllabus_unit", "") or "",
                "difficulty": raw.get("difficulty") or level,
                "source": raw.get("source", "") or "",
                "cognitive_demand": demand,
                "cognitive_rank": int(rank),
            })
        self.table.add(prepared)
        self.ensure_fts_index()

    def count(self) -> int:
        return self.table.count_rows()

    def _row_to_dict(self, r: dict) -> dict:
        dist = r.get("_distance")
        if dist is None:
            dist = r.get("distance")
        if dist is None:
            dist = r.get("_score")
        return {
            "id": r.get("id", ""),
            "text": r.get("text", ""),
            "doc_id": r.get("doc_id", ""),
            "page_num": int(r.get("page_num", 0) or 0),
            "level": r.get("level", "") or "",
            "topic": r.get("topic", "") or "",
            "tier": r.get("tier"),
            "subtopic": r.get("subtopic", "") or "",
            "syllabus_unit": r.get("syllabus_unit", "") or "",
            "difficulty": r.get("difficulty", "") or "",
            "source": r.get("source", "") or "",
            "cognitive_demand": r.get("cognitive_demand", "") or "",
            "cognitive_rank": r.get("cognitive_rank"),
            "_distance": float(dist) if dist is not None else None,
        }

    def _apply_where(self, search, predicate: Optional[str]):
        if not predicate:
            return search
        try:
            return search.where(predicate, prefilter=True)
        except TypeError:
            return search.where(predicate)

    def _filter_permitted(
        self,
        rows: List[dict],
        student_tier: int,
        relaxed: bool,
        earlier: bool = False,
    ) -> List[dict]:
        allowed = (
            earlier_tiers(student_tier)
            if earlier
            else permitted_tiers(student_tier, relaxed=relaxed)
        )
        kept: List[dict] = []
        for r in rows:
            raw = r.get("tier")
            try:
                if int(raw) in allowed:
                    kept.append(r)
            except (TypeError, ValueError):
                continue
        return kept

    def _dense_search(
        self,
        vector: List[float],
        predicate: Optional[str],
        limit: int,
        student_tier: int,
    ) -> List[dict]:
        search = (
            self.table.search(vector)
            .distance_type("cosine")
            .limit(limit)
        )
        search = self._apply_where(search, predicate)
        results = search.to_list()
        return [self._row_to_dict(r) for r in results]

    def _fts_search(
        self,
        question_text: str,
        predicate: Optional[str],
        limit: int,
        student_tier: int,
    ) -> Optional[List[dict]]:
        global _FTS_FALLBACK_LOGGED
        del student_tier
        # Punctuation such as "?" or ":" is query syntax to the FTS parser.
        fts_query = " ".join(_tokenize(question_text))
        if not fts_query:
            return []
        try:
            search = self.table.search(fts_query, query_type="fts").limit(limit)
            search = self._apply_where(search, predicate)
            results = search.to_list()
            return [self._row_to_dict(r) for r in results]
        except Exception:
            if not _FTS_FALLBACK_LOGGED:
                print(
                    "LanceDB FTS index unavailable; using BM25 on the "
                    "tier-filtered dense pool only."
                )
                _FTS_FALLBACK_LOGGED = True
            return None

    def _pool_bm25_order(self, question_text: str, rows: List[dict]) -> List[str]:
        texts = [r["text"] for r in rows]
        bm25 = _bm25_scores(question_text, texts)
        return [
            rows[i]["id"]
            for i in sorted(range(len(rows)), key=lambda i: bm25[i], reverse=True)
            if rows[i].get("id")
        ]

    def _fuse_hybrid(
        self,
        dense_rows: List[dict],
        question_text: Optional[str],
        predicate: Optional[str],
        retrieve_k: int,
        rrf_k: int,
        student_tier: int,
        hybrid_rrf: bool,
    ) -> List[dict]:
        rows = dense_rows
        if not hybrid_rrf or not question_text or not question_text.strip():
            return rows[:retrieve_k]

        id_order_dense = [r["id"] for r in rows if r.get("id")]
        fts_rows = self._fts_search(question_text, predicate, retrieve_k, student_tier)
        if fts_rows is not None:
            lexical_order = [r["id"] for r in fts_rows if r.get("id")]
            id_to_row = {r["id"]: r for r in rows + fts_rows if r.get("id")}
        elif len(rows) >= 2:
            lexical_order = self._pool_bm25_order(question_text, rows)
            id_to_row = {r["id"]: r for r in rows if r.get("id")}
        else:
            return rows[:retrieve_k]

        if not lexical_order:
            return rows[:retrieve_k]

        fused_ids = reciprocal_rank_fusion(
            [id_order_dense, lexical_order],
            k=rrf_k,
            top_n=retrieve_k,
        )
        fused = [id_to_row[i] for i in fused_ids if i in id_to_row]
        return fused[:retrieve_k]

    def query(
        self,
        vector: List[float],
        level: Optional[str] = None,
        retrieve_k: int = 20,
        level_mode: str = "strict",
        level_penalty: float = 0.15,
        hybrid_rrf: bool = True,
        rrf_k: int = 60,
        question_text: Optional[str] = None,
        gate_topic: Optional[str] = None,
        gate_subtopic: Optional[str] = None,
        gate_cognitive_rank: Optional[int] = None,
    ) -> List[dict]:
        """
        Vector + optional FTS search under a curriculum gate.

        level_mode:
          - strict / exact: student tier only
          - adjacent / soft / ceiling: student plus adjacent tiers only
          - earlier: exams below the student, with no topic or cognitive gate
        """
        del level_penalty
        student_tier = parse_student_level(level)
        if student_tier is None:
            return []

        mode = (level_mode or "strict").lower().strip()
        earlier = mode == "earlier"
        relaxed = mode in ("soft", "ceiling", "adjacent")
        if earlier:
            # The student's own pages already failed. Search the earlier exams by
            # the question itself so a topic tag cannot hide the original lesson.
            gate_topic = None
            gate_subtopic = None
            gate_cognitive_rank = None
        predicate = curriculum_predicate(
            student_tier,
            relaxed=relaxed,
            earlier=earlier,
            cognitive_rank=gate_cognitive_rank,
            topic=gate_topic,
            subtopic=gate_subtopic,
        )
        self.last_predicates.append(predicate)

        rows = self._dense_search(vector, predicate, retrieve_k, student_tier)
        rows = self._filter_permitted(rows, student_tier, relaxed, earlier=earlier)
        fused = self._fuse_hybrid(
            dense_rows=rows,
            question_text=question_text,
            predicate=predicate,
            retrieve_k=retrieve_k,
            rrf_k=rrf_k,
            student_tier=student_tier,
            hybrid_rrf=hybrid_rrf,
        )
        return self._filter_permitted(fused, student_tier, relaxed, earlier=earlier)

    def query_two_stage(
        self,
        vector: List[float],
        level: Optional[str],
        retrieve_k: int,
        hybrid_rrf: bool,
        rrf_k: int,
        question_text: Optional[str],
        level_penalty: float = 0.15,
        min_rows: int = 3,
        gate_topic: Optional[str] = None,
        gate_subtopic: Optional[str] = None,
        gate_cognitive_rank: Optional[int] = None,
        allow_adjacent: bool = True,
    ) -> Tuple[List[dict], bool]:
        """
        Progressive curriculum gate, stopping at the first stage with enough rows:
        exact tier + topic, exact tier without topic, then adjacent tiers without topic.
        Returns (rows, used_adjacent).
        """
        del level_penalty
        need = max(1, min(min_rows, retrieve_k))
        common = dict(
            vector=vector,
            level=level,
            retrieve_k=retrieve_k,
            hybrid_rrf=hybrid_rrf,
            rrf_k=rrf_k,
            question_text=question_text,
            gate_cognitive_rank=gate_cognitive_rank,
        )
        rows = self.query(
            level_mode="strict",
            gate_topic=gate_topic,
            gate_subtopic=gate_subtopic,
            **common,
        )
        if len(rows) >= need:
            return rows, False
        if gate_topic or gate_subtopic:
            rows = self.query(level_mode="strict", **common)
            if len(rows) >= need:
                return rows, False
        if not allow_adjacent:
            return rows, False
        return self.query(level_mode="adjacent", **common), True
