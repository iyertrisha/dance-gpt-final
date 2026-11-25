"""Curriculum-boundary helpers: cognitive demand, adjacent tiers, topic tree."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

_REPO_ROOT = Path(__file__).resolve().parent.parent
_HIERARCHY_PATH = _REPO_ROOT / "data" / "curriculum_hierarchy.json"

COGNITIVE_ORDER: List[str] = [
    "recall",
    "explanation",
    "application",
    "analysis",
    "advanced_interpretation",
]
COGNITIVE_TO_RANK = {name: i + 1 for i, name in enumerate(COGNITIVE_ORDER)}
DEFAULT_COGNITIVE = "explanation"


class InvalidCurriculumError(ValueError):
    pass


def canonical_cognitive(name: Optional[str], required: bool = False) -> str:
    raw = (name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not raw:
        if required:
            raise InvalidCurriculumError("cognitive_demand is required")
        return DEFAULT_COGNITIVE
    aliases = {
        "interpret": "advanced_interpretation",
        "interpretation": "advanced_interpretation",
        "advanced": "advanced_interpretation",
        "explain": "explanation",
        "apply": "application",
        "analyse": "analysis",
        "analyze": "analysis",
    }
    raw = aliases.get(raw, raw)
    if raw not in COGNITIVE_TO_RANK:
        raise InvalidCurriculumError(
            f"Invalid cognitive demand {name!r}. Use one of: {', '.join(COGNITIVE_ORDER)}."
        )
    return raw


def validate_cognitive(name: Optional[str], required: bool = False) -> int:
    return COGNITIVE_TO_RANK[canonical_cognitive(name, required=required)]


def adjacent_tiers(student_tier: int) -> Set[int]:
    t = int(student_tier)
    out = {t}
    if t - 1 >= 1:
        out.add(t - 1)
    if t + 1 <= 4:
        out.add(t + 1)
    return out


def earlier_tiers(student_tier: int) -> Set[int]:
    """Exams below the student. Never includes the student's tier or a higher one."""
    t = int(student_tier)
    return {i for i in range(1, t)}


def permitted_tiers(student_tier: int, relaxed: bool = False) -> Set[int]:
    t = int(student_tier)
    if relaxed:
        return adjacent_tiers(t)
    return {t}


@lru_cache(maxsize=8)
def _load_hierarchy_file(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def load_hierarchy(path: Optional[Path] = None) -> Dict[str, dict]:
    topics = _load_hierarchy_file(path or _HIERARCHY_PATH).get("topics")
    return topics if isinstance(topics, dict) else {}


def load_aliases(path: Optional[Path] = None) -> Dict[str, List[str]]:
    """Corpus spelling variants keyed by canonical topic or subtopic name."""
    raw = _load_hierarchy_file(path or _HIERARCHY_PATH).get("aliases")
    if not isinstance(raw, dict):
        return {}
    return {str(k): [str(v).lower() for v in vs or []] for k, vs in raw.items()}


def _name_terms(name: str) -> List[str]:
    return [name.lower()] + load_aliases().get(name, [])


def topic_parent(topic: str, hierarchy: Optional[Dict[str, dict]] = None) -> str:
    tree = hierarchy if hierarchy is not None else load_hierarchy()
    node = tree.get(topic) or {}
    return str(node.get("parent") or "")


def topic_subtopics(topic: str, hierarchy: Optional[Dict[str, dict]] = None) -> List[str]:
    tree = hierarchy if hierarchy is not None else load_hierarchy()
    node = tree.get(topic) or {}
    subs = node.get("subtopics") or []
    return [str(s) for s in subs]


# Too broad to narrow retrieval: nearly every chunk is about these.
UNGATED_TOPICS = {"bharatanatyam", "general", "questionpaper"}


def canonical_topic(name: Optional[str], hierarchy: Optional[Dict[str, dict]] = None) -> Tuple[str, str]:
    """Map a topic or subtopic name onto the hierarchy. Returns (topic, subtopic) or ("", "")."""
    raw = (name or "").strip().lower()
    if not raw or raw in UNGATED_TOPICS:
        return "", ""
    tree = hierarchy if hierarchy is not None else load_hierarchy()
    for topic, node in tree.items():
        if raw in _name_terms(topic):
            return ("", "") if topic.lower() in UNGATED_TOPICS else (topic, "")
    for topic, node in tree.items():
        for sub in node.get("subtopics") or []:
            if raw in _name_terms(str(sub)):
                return topic, str(sub)
    return "", ""


def infer_topic_from_text(text: str, hierarchy: Optional[Dict[str, dict]] = None) -> str:
    s = (text or "").lower()
    tree = hierarchy if hierarchy is not None else load_hierarchy()
    for topic, node in tree.items():
        if topic.lower() in UNGATED_TOPICS:
            continue
        if _mentions(s, topic):
            return topic
        for sub in node.get("subtopics") or []:
            if _mentions(s, str(sub)):
                return topic
    return ""


@lru_cache(maxsize=512)
def _word_re(phrase: str) -> "re.Pattern[str]":
    pattern = re.escape(phrase).replace(r"\ ", r"\s+")
    return re.compile(rf"\b{pattern}s?\b")


def _has_word(text: str, phrase: str) -> bool:
    return _word_re(phrase).search(text) is not None


def _mentions(text: str, name: str) -> bool:
    return any(_has_word(text, term) for term in _name_terms(name))


_DEMAND_CUES = [
    ("advanced_interpretation", ("interpret", "interpretation", "rasa theory", "rasa sutra", "aesthetic theory")),
    ("analysis", ("compare", "analyse", "analyze", "contrast", "distinguish", "differentiate")),
    ("application", ("apply", "identify in", "demonstrate", "illustrate with")),
    ("explanation", ("explain", "why", "describe", "discuss", "elaborate")),
    ("recall", ("define", "list", "name the", "what is", "what are", "who is", "who was", "write short note")),
]


def infer_cognitive_demand(text: str) -> str:
    s = (text or "").lower()
    for demand, cues in _DEMAND_CUES:
        if any(_has_word(s, cue) for cue in cues):
            return demand
    return DEFAULT_COGNITIVE


def cognitive_gate_ceiling(inferred_rank: int) -> int:
    """A recall question may still be answered from explanatory text; never gate below explanation."""
    return max(int(inferred_rank), COGNITIVE_TO_RANK[DEFAULT_COGNITIVE])


def infer_subtopic(text: str, topic: str, hierarchy: Optional[Dict[str, dict]] = None) -> str:
    """Most-mentioned subtopic; chunks under a broad or unknown topic search the whole tree."""
    s = (text or "").lower()
    tree = hierarchy if hierarchy is not None else load_hierarchy()
    if topic in tree and topic.lower() not in UNGATED_TOPICS:
        candidates = topic_subtopics(topic, tree)
    else:
        candidates = [str(sub) for node in tree.values() for sub in node.get("subtopics") or []]
    best, best_n = "", 0
    for sub in candidates:
        n = sum(len(_word_re(term).findall(s)) for term in _name_terms(sub))
        if n > best_n:
            best, best_n = sub, n
    return best


def sql_in_int(field: str, values: Iterable[int]) -> str:
    ints = sorted({int(v) for v in values})
    if not ints:
        return "1 = 0"
    if len(ints) == 1:
        return f"{field} = {ints[0]}"
    return f"{field} IN ({', '.join(str(v) for v in ints)})"


def _sql_str(value: str) -> str:
    return value.replace("'", "''")


def curriculum_predicate(
    student_tier: int,
    *,
    relaxed: bool = False,
    earlier: bool = False,
    cognitive_rank: Optional[int] = None,
    topic: Optional[str] = None,
    subtopic: Optional[str] = None,
) -> str:
    tiers = (
        earlier_tiers(student_tier)
        if earlier
        else permitted_tiers(student_tier, relaxed=relaxed)
    )
    parts = [sql_in_int("tier", tiers)]
    if cognitive_rank is not None:
        parts.append(f"cognitive_rank <= {int(cognitive_rank)}")
    parent = topic_parent(topic) if topic else ""
    topic_names = _unique([subtopic, topic, parent])
    # A topic gate admits chunks tagged with any of that topic's subtopics.
    subtopic_names = _unique([subtopic, topic, parent] + (topic_subtopics(topic) if topic else []))
    if topic_names:
        parts.append(
            f"({_sql_in_str('topic', topic_names)} OR {_sql_in_str('subtopic', subtopic_names)})"
        )
    return " AND ".join(parts)


def _unique(names: Iterable[Optional[str]]) -> List[str]:
    out: List[str] = []
    for name in names:
        if name and name not in out:
            out.append(name)
    return out


def _sql_in_str(field: str, values: List[str]) -> str:
    quoted = ", ".join(f"'{_sql_str(v)}'" for v in values)
    return f"{field} IN ({quoted})"
