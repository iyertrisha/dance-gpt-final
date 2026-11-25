"""
RAG orchestration: retrieval (hybrid RRF, tier ceiling), rerank, CRAG, Gemini generation.
"""

import json
import os
import re
from pathlib import Path
from typing import Any, List, Optional, Set, Tuple

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_REPO_ROOT / ".env")
load_dotenv()

from curriculum import (
    canonical_cognitive,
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
from lancedb_client import LanceDBClient
from openai import OpenAI
from tiers import is_above, levels_above, parse_student_level

LAST_TRACE: dict = {}

# Gemini OpenAI-compatible endpoint.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
LLM_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest")


def _max_tokens(n: int) -> int:
    return n


def _level_max_tokens(student_tier: int) -> int:
    """Preliminary and Junior stay short. Intermediate is in between. Senior can elaborate."""
    tier = int(student_tier)
    if tier <= 2:
        return 220
    if tier == 3:
        return 450
    return 900


NO_MATERIAL_REPLY = (
    "I don't have information on that in the provided materials. "
    "Try rephrasing your question or asking about a specific syllabus topic."
)

SET_LEVEL_REPLY = (
    "Set your exam level to Preliminary, Junior, Intermediate, or Senior "
    "before asking the tutor. Retrieval stays off until a real Gandharva tier is selected."
)


def _length_instruction(student_tier: int) -> str:
    tier = int(student_tier)
    if tier <= 2:
        return (
            "Answer in 2–4 sentences, in plain wording. "
            "If this topic is usually taught at a higher exam, still answer it, "
            "but do not write the full higher-exam essay."
        )
    if tier == 3:
        return (
            "Answer in one or two short paragraphs. "
            "If this topic is usually taught at a higher exam, still answer it "
            "without a full Senior essay."
        )
    return (
        "Write a long, elaborate answer in several paragraphs, not a one-line definition. "
        "Cover the meaning, the category, where it is performed, its structure, "
        "and any counts or names."
    )


def _system_prompt_for_level(
    level: str,
    student_tier: int,
    earlier: bool = False,
    from_knowledge: bool = False,
) -> str:
    length = _length_instruction(student_tier)
    if from_knowledge:
        return (
            "You are an AI tutor for Bharatanatyam Gandharva exams. "
            f"The student is preparing for the {level} exam (tier {student_tier}). "
            "The syllabus excerpts do not cover this question. "
            "Answer from general Bharatanatyam knowledge. "
            "Do not claim the syllabus pages stated this. "
            + length
        )
    prompt = (
        "You are an AI tutor for Bharatanatyam Gandharva exams. "
        f"The student is preparing for the {level} exam (tier {student_tier}). "
        "Use the exam study excerpts when they answer the question. "
        + length
    )
    if int(student_tier) >= 4:
        prompt += " Stay inside those excerpts when they contain the facts."
        if earlier:
            prompt += (
                " The Senior pages do not state this topic. The excerpts are from earlier Gandharva exams. "
                "Explain that earlier material completely, in Senior revision wording."
            )
    return prompt


def _truthy(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except ValueError:
        return default


def _generation_kwargs(temperature: float) -> dict:
    """Generation controls used by experiments and recorded in the trace."""
    kwargs: dict = {
        "temperature": _float_env("RAG_GENERATION_TEMPERATURE", temperature),
    }
    seed = os.environ.get("RAG_SEED", "").strip()
    if seed:
        try:
            kwargs["seed"] = int(seed)
        except ValueError:
            pass
    return kwargs


def _llm_client(api_key: str) -> OpenAI:
    return OpenAI(api_key=api_key, base_url=GEMINI_BASE_URL)


def _has_term(text: str, phrase: str) -> bool:
    pattern = re.escape(phrase).replace(r"\ ", r"\s+")
    return re.search(rf"\b{pattern}s?\b", text or "", flags=re.IGNORECASE) is not None


# A programming request is refused even when it also mentions a dance word.
_CS_PATTERNS = (
    r"\bpython\b",
    r"\bjavascript\b",
    r"\btypescript\b",
    r"\bjava\b",
    r"\bc\+\+",
    r"\bc#\b",
    r"\bprogramming\b",
    r"\balgorithms?\b",
    r"\bdata structures?\b",
    r"\bleetcode\b",
    r"\bgithub\b",
    r"\bsql\b",
    r"\bcompiler\b",
    r"\bcompile[rd]?\b",
    r"\bdebug(?:ging)?\b",
    r"\bsyntax error\b",
    r"\bmachine learning\b",
    r"\bneural networks?\b",
    r"\breverse a list\b",
    r"\bwrite a function\b",
    r"\bwrite code\b",
    r"\bsource code\b",
    r"\bpseudocode\b",
    r"\bcoding\b",
    r"\bcode\b",
)

# General Bharatanatyam vocabulary that is not a curriculum-gate topic.
_DANCE_TERMS = (
    "arangetram",
    "arangettram",
    "bharatanatyam",
    "bharatnatyam",
    "bharathanatyam",
    "margam",
    "natyam",
    "natya",
    "nritya",
    "nritta",
    "hasta",
    "adavu",
    "abhinaya",
    "gandharva",
    "rasa",
    "bhava",
    "sanchari",
    "mudra",
    "tala",
    "raga",
    "varnam",
    "tillana",
    "thillana",
    "alarippu",
    "alaripu",
    "jatiswaram",
    "jathiswaram",
    "lasya",
    "tandava",
    "nattuvangam",
    "mridangam",
    "sollukattu",
    "pushpanjali",
    "shabdam",
    "padam",
    "javali",
    "keertanam",
    "kirtanam",
    "asamyuta",
    "samyuta",
    "korvai",
    "teermanam",
    "aramandi",
    "araimandi",
    "nataraja",
    "devadasi",
    "dance",
)

_DANCE_ADJACENT = ("rhythm", "gesture", "recital", "choreography", "debut", "temple")


def _looks_like_cs(question: str) -> bool:
    text = question or ""
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in _CS_PATTERNS)


def _looks_like_dance(question: str) -> bool:
    if infer_topic_from_text(question):
        return True
    return any(_has_term(question, term) for term in _DANCE_TERMS)


def question_domain(question: str) -> str:
    """Lexicon label: cs, dance, or unsure. Unsure is resolved by one classifier call."""
    if _looks_like_cs(question):
        return "cs"
    if _looks_like_dance(question):
        return "dance"
    return "unsure"


def decide_route(domain: str, has_grounded_chunks: bool) -> str:
    """corpus, llm_fallback, or refused. Only computer science and other non-dance questions are refused."""
    if domain != "dance":
        return "refused"
    if has_grounded_chunks:
        return "corpus"
    return "llm_fallback"


def _classify_domain(client: OpenAI, question: str) -> str:
    """Label an unsure question. Dance-adjacent wording is biased toward dance."""
    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\n"
                        "Classify it as exactly one of: cs, dance, other.\n"
                        "cs = computer science, programming, or software.\n"
                        "dance = Bharatanatyam, Indian classical dance, or a dance-adjacent topic.\n"
                        "other = everything else.\n"
                        "If it is dance-adjacent, choose dance.\n"
                        'Return ONLY JSON: {"domain":"cs|dance|other"}'
                    ),
                }
            ],
            temperature=0.0,
            max_tokens=_max_tokens(80),
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
            raw = re.sub(r"\s*```\s*$", "", raw)
        data = json.loads(raw)
        domain = str(data.get("domain") or "").strip().lower() if isinstance(data, dict) else ""
        if domain in ("cs", "dance", "other"):
            return domain
    except Exception:
        pass
    if any(_has_term(question, term) for term in _DANCE_ADJACENT):
        return "dance"
    return "other"


def _knowledge_fallback_answer(
    client: OpenAI,
    question: str,
    level: str,
    student_tier: int,
    history: Optional[List[dict]] = None,
) -> str:
    system_prompt = _system_prompt_for_level(
        level, student_tier, from_knowledge=True
    )
    messages: List[dict] = [{"role": "system", "content": system_prompt}]
    if history:
        for msg in history[-6:]:
            messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": question})
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        max_tokens=_level_max_tokens(student_tier),
        **_generation_kwargs(0.7),
    )
    return (response.choices[0].message.content or "").strip()


def answer_from_route(
    client: OpenAI,
    question: str,
    level: str,
    student_tier: int,
    has_grounded_chunks: bool,
    history: Optional[List[dict]] = None,
    domain: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Refuse non-dance questions. Dance questions without grounded excerpts get a knowledge answer.
    Corpus generation is left to the caller when the route is corpus.
    """
    resolved = domain if domain is not None else question_domain(question)
    if resolved == "unsure":
        resolved = _classify_domain(client, question)
    route = decide_route(resolved, has_grounded_chunks)
    if route == "refused":
        return NO_MATERIAL_REPLY, "refused"
    if route == "llm_fallback":
        return (
            _knowledge_fallback_answer(client, question, level, student_tier, history),
            "llm_fallback",
        )
    return "", "corpus"


def _expand_queries_mqe(
    client: OpenAI,
    question: str,
    level: str,
    num_variants: int,
) -> List[str]:
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "user",
                "content": (
                    f"You are helping a {level}-level Bharatanatyam Gandharva exam student "
                    "find study material.\n\n"
                    f"Original question: {question}\n\n"
                    f"Write exactly {num_variants} short search queries (one line each, no numbering) "
                    "that would retrieve relevant textbook or syllabus content. "
                    "Use different wording from the original when possible."
                ),
            }
        ],
        temperature=0.3,
        max_tokens=_max_tokens(200),
    )
    raw = (resp.choices[0].message.content or "").strip()
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    # Strip leading bullets / numbers
    cleaned = []
    for ln in lines:
        ln = re.sub(r"^[\d.\)\-\*]+\s*", "", ln).strip()
        if ln:
            cleaned.append(ln)
    return cleaned[:num_variants]


def _hyde_passage(client: OpenAI, question: str, level: str) -> str:
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "user",
                "content": (
                    f"You are a {level}-level Bharatanatyam theory student answering an exam question.\n\n"
                    f"Question: {question}\n\n"
                    "Write a short hypothetical paragraph (3–5 sentences) that could appear in a syllabus "
                    "or textbook and directly addresses the question. Use precise dance-theory terms. "
                    "Output only the paragraph, no preamble."
                ),
            }
        ],
        temperature=0.4,
        max_tokens=_max_tokens(350),
    )
    return (resp.choices[0].message.content or "").strip()


def _fallback_curriculum_rewrite(question: str) -> dict:
    topic = infer_topic_from_text(question)
    demand = infer_cognitive_demand(question)
    return {
        "query": question,
        "topic": topic,
        "subtopic": infer_subtopic(question, topic),
        "cognitive_demand": demand,
    }


def _rewrite_query_for_curriculum(
    client: Optional[OpenAI],
    question: str,
    level: str,
) -> dict:
    fallback = _fallback_curriculum_rewrite(question)
    if client is None:
        return fallback
    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Student exam level: {level} (Gandharva Bharatanatyam exams).\n"
                        f"Question: {question}\n\n"
                        "Rewrite this as a short Bharatanatyam syllabus search query and infer curriculum metadata. "
                        "Keep the student's own terms; do not add other art forms.\n"
                        "Return ONLY JSON: "
                        '{"query":"...","topic":"","subtopic":"","cognitive_demand":'
                        '"recall|explanation|application|analysis|advanced_interpretation"}'
                    ),
                }
            ],
            temperature=0.0,
            max_tokens=_max_tokens(200),
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
            raw = re.sub(r"\s*```\s*$", "", raw)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return fallback
        query = str(data.get("query") or question).strip() or question
        # The gate only accepts names that exist in the curriculum hierarchy.
        topic, subtopic = canonical_topic(str(data.get("topic") or ""))
        sub_topic, sub_name = canonical_topic(str(data.get("subtopic") or ""))
        if sub_name and (not topic or sub_topic == topic):
            topic, subtopic = sub_topic, sub_name
        if not topic:
            topic, subtopic = fallback["topic"], fallback["subtopic"]
        try:
            demand = canonical_cognitive(str(data.get("cognitive_demand") or fallback["cognitive_demand"]))
        except Exception:
            demand = fallback["cognitive_demand"]
        return {
            "query": query,
            "topic": topic,
            "subtopic": subtopic,
            "cognitive_demand": demand,
        }
    except Exception:
        return fallback


def judge_curriculum_evidence(
    client: OpenAI,
    question: str,
    chunks: List[dict],
    level: Optional[str] = None,
    student_tier: Optional[int] = None,
) -> Tuple[str, dict]:
    chunks = [c for c in chunks if c.get("text")]
    if not chunks:
        return "IRRELEVANT", {"relevance": "no evidence", "level": "", "topic": "", "demand": ""}
    if student_tier is not None:
        in_level = [c for c in chunks if not is_above(c.get("tier"), student_tier)]
        if not in_level:
            return "ADVANCED", {
                "relevance": "only above-level evidence retrieved",
                "level": "advanced",
                "topic": "",
                "demand": "",
            }
        # Above-level rows never count toward an ALIGNED verdict.
        chunks = in_level
    preview = "\n---\n".join(
        f"[{c.get('level') or 'tier ' + str(c.get('tier'))} syllabus]\n{c['text'][:1200]}"
        for c in chunks[:4]
    )
    higher = levels_above(student_tier) if student_tier is not None else []
    higher_s = ", ".join(higher) if higher else "none"
    request_messages = [
        {
            "role": "user",
            "content": (
                f"Question: {question}\n"
                f"Student level: {level or 'unknown'} (tier {student_tier}).\n"
                f"Higher tiers: {higher_s}\n\n"
                f"Excerpts (each labelled with the exam syllabus it comes from):\n{preview}\n\n"
                "Judge semantic relevance, curriculum-level compatibility, topic alignment, "
                "and cognitive-demand compatibility.\n"
                "Return ONLY JSON: "
                '{"grade":"ALIGNED|AMBIGUOUS|ADVANCED|IRRELEVANT",'
                '"relevance":"","level":"","topic":"","demand":""}\n'
                "ALIGNED: the excerpts answer the question at the student's level. "
                "Material from the student's own syllabus is at their level even when it is terse or technical.\n"
                "AMBIGUOUS: partly relevant, or unclear whether it answers the question. "
                "Exam questions that only mention the topic without answering it are AMBIGUOUS.\n"
                "ADVANCED: relevant, but answering needs theory that belongs to a higher tier.\n"
                "IRRELEVANT: the excerpts do not address the question."
            ),
        }
    ]
    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(200),
            response_format={"type": "json_object"},
        )
    except Exception:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(200),
        )
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```\s*$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    grade = str(data.get("grade") or "").upper()
    if grade not in ("ALIGNED", "AMBIGUOUS", "ADVANCED", "IRRELEVANT"):
        low = raw.lower()
        if "advanced" in low:
            grade = "ADVANCED"
        elif "irrelevant" in low:
            grade = "IRRELEVANT"
        elif "aligned" in low or "relevant" in low:
            grade = "ALIGNED"
        else:
            grade = "AMBIGUOUS"
    reasons = {
        "relevance": str(data.get("relevance") or ""),
        "level": str(data.get("level") or ""),
        "topic": str(data.get("topic") or ""),
        "demand": str(data.get("demand") or ""),
    }
    return grade, reasons


def _grade_relevance(
    client: OpenAI,
    question: str,
    chunk_texts: List[str],
    level: Optional[str] = None,
    student_tier: Optional[int] = None,
) -> str:
    chunks = [{"text": t, "tier": student_tier} for t in chunk_texts]
    grade, _ = judge_curriculum_evidence(
        client, question, chunks, level=level, student_tier=student_tier
    )
    return "relevant" if grade == "ALIGNED" else grade.lower()


def _can_simplify_advanced(
    client: OpenAI,
    question: str,
    chunks: List[dict],
    level: str,
    student_tier: int,
) -> bool:
    preview = "\n---\n".join(
        f"[{c.get('level') or 'tier ' + str(c.get('tier'))} syllabus]\n{(c.get('text') or '')[:800]}"
        for c in chunks[:4]
    )
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Student level: {level} (tier {student_tier}).\n"
                    f"Question: {question}\n\n"
                    f"Adjacent-level excerpts:\n{preview}\n\n"
                    "Reply yes only if both hold: the excerpts answer the question, and the answer "
                    "can be simplified to the student's exam level without teaching above-level "
                    "repertoire or theory. Otherwise reply no. Reply with one word: yes or no."
                ),
            }
        ],
        temperature=0.0,
        max_tokens=_max_tokens(5),
    )
    return "yes" in (resp.choices[0].message.content or "").strip().lower()


def _verify_answer_grounded(
    client: OpenAI,
    question: str,
    chunk_texts: List[str],
    answer: str,
    level: str,
) -> dict:
    preview = "\n---\n".join(t[:1400] for t in chunk_texts[:6])
    request_messages = [
        {
            "role": "user",
            "content": (
                "You are verifying a tutoring answer against retrieved evidence.\n\n"
                f"Student level: {level}\n"
                f"Question: {question}\n\n"
                f"Evidence:\n{preview}\n\n"
                f"Answer:\n{answer}\n\n"
                "Return ONLY JSON: "
                '{"supported":true,"correct":true,"curriculum_safe":true,"reason":"short"}\n'
                "supported=true only if every factual claim is stated in, or directly follows from, the evidence.\n"
                "correct=true only if nothing in the answer contradicts the evidence or is factually wrong.\n"
                "curriculum_safe=true only if the answer stays at the student's exam level.\n"
                "Ignore framing that only restates the setting (that the topic is part of Bharatanatyam "
                "or the Gandharva exam); judge the factual claims."
            ),
        }
    ]
    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(300),
            response_format={"type": "json_object"},
        )
    except Exception:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(300),
        )
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```\s*$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        "supported": _json_true(data.get("supported")),
        "correct": _json_true(data.get("correct")),
        "curriculum_safe": _json_true(data.get("curriculum_safe")),
        "reason": str(data.get("reason") or ""),
    }


def _json_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


def _answer_passes_critic(verdict: dict) -> bool:
    return bool(
        verdict.get("supported")
        and verdict.get("correct")
        and verdict.get("curriculum_safe")
    )


def _generate_with_critic(
    client: OpenAI,
    messages: List[dict],
    question: str,
    chunk_texts: List[str],
    level: str,
    system_prompt: str,
    context_section: str,
    enable_verify: bool,
    max_tokens: Optional[int] = None,
    keep_dance_answer: bool = False,
) -> Tuple[str, dict]:
    gen_kwargs = _generation_kwargs(0.7)
    if max_tokens is not None:
        gen_kwargs["max_tokens"] = _max_tokens(max_tokens)
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        **gen_kwargs,
    )
    answer = (response.choices[0].message.content or "").strip()
    verdict = {"supported": True, "correct": True, "curriculum_safe": True, "reason": "verify off"}
    if not enable_verify:
        return answer, verdict
    verdict = _verify_answer_grounded(client, question, chunk_texts, answer, level)
    if _answer_passes_critic(verdict):
        return answer, verdict
    retry_messages = list(messages)
    retry_messages[0] = {
        "role": "system",
        "content": (
            f"{system_prompt}\n\n{context_section}\n\n"
            "The previous draft failed verification "
            f"({verdict.get('reason') or 'unsupported or incorrect'}). "
            "Rewrite using only the supplied evidence and this student's exam level. "
            "Keep the requested answer length."
        ),
    }
    retry_kwargs = _generation_kwargs(0.0)
    if max_tokens is not None:
        retry_kwargs["max_tokens"] = _max_tokens(max_tokens)
    retry = client.chat.completions.create(
        model=LLM_MODEL,
        messages=retry_messages,
        **retry_kwargs,
    )
    answer = (retry.choices[0].message.content or "").strip()
    verdict = _verify_answer_grounded(client, question, chunk_texts, answer, level)
    if _answer_passes_critic(verdict):
        return answer, verdict
    # A dance answer that is supported and correct stays, even if the wording ran long.
    if keep_dance_answer and verdict.get("supported") and verdict.get("correct"):
        return answer, verdict
    return NO_MATERIAL_REPLY, verdict


def _dedupe_chunks_by_id(chunks: List[dict]) -> List[dict]:
    """Drop repeated ids and repeated text (the same PDF is sometimes indexed twice)."""
    seen_ids: Set[str] = set()
    seen_texts: Set[str] = set()
    out: List[dict] = []
    for c in chunks:
        cid = c.get("id") or ""
        text_key = " ".join((c.get("text") or "").split()).lower()
        if (cid and cid in seen_ids) or (text_key and text_key in seen_texts):
            continue
        if cid:
            seen_ids.add(cid)
        if text_key:
            seen_texts.add(text_key)
        out.append(c)
    return out


def _collect_retrieval_queries(
    client: Optional[OpenAI],
    question: str,
    level: str,
) -> List[str]:
    queries = [question]
    if client and _truthy("RAG_ENABLE_MQE", "0"):
        n = max(1, min(5, _int_env("RAG_MQE_VARIANTS", 3)))
        try:
            extra = _expand_queries_mqe(client, question, level, n)
            for q in extra:
                if q and q not in queries:
                    queries.append(q)
        except Exception:
            pass
    if client and _truthy("RAG_ENABLE_HYDE", "0"):
        try:
            hypo = _hyde_passage(client, question, level)
            if hypo and hypo not in queries:
                queries.append(hypo)
        except Exception:
            pass
    return queries


def _retrieve_for_vector(
    lancedb: LanceDBClient,
    embedder: EmbeddingService,
    query_text: str,
    original_question: str,
    level: Optional[str],
    retrieve_k: int,
    level_mode: str,
    level_penalty: float,
    hybrid_rrf: bool,
    rrf_k: int,
    two_stage_min: int,
    use_two_stage: bool,
    gate_topic: Optional[str] = None,
    gate_subtopic: Optional[str] = None,
    gate_cognitive_rank: Optional[int] = None,
) -> List[dict]:
    if parse_student_level(level) is None:
        return []
    vec = embedder.embed(query_text)
    extra = dict(
        gate_topic=gate_topic,
        gate_subtopic=gate_subtopic,
        gate_cognitive_rank=gate_cognitive_rank,
    )
    if use_two_stage:
        rows, _ = lancedb.query_two_stage(
            vector=vec,
            level=level,
            retrieve_k=retrieve_k,
            hybrid_rrf=hybrid_rrf,
            rrf_k=rrf_k,
            question_text=original_question,
            level_penalty=level_penalty,
            min_rows=two_stage_min,
            **extra,
        )
        return rows
    return lancedb.query(
        vector=vec,
        level=level,
        retrieve_k=retrieve_k,
        level_mode=level_mode,
        level_penalty=level_penalty,
        hybrid_rrf=hybrid_rrf,
        rrf_k=rrf_k,
        question_text=original_question,
        **extra,
    )


STUDY_CARDS_SYSTEM = """You are creating exam flashcards for Bharatanatyam Gandharva theory students.
Output ONLY a single JSON object, no markdown code fences, no explanation before or after.
The object must be: {{"cards":[{{"front":"string","back":"string"}}, ...]}}
Rules:
- Each "front" is a concise question, term, or prompt suitable for spaced repetition; "back" is a short, accurate answer.
- Ground every pair ONLY in the syllabus excerpts provided in the user message. Do not invent facts not present there.
- Prefer exactly {num_cards} pairs; if the excerpts contain fewer distinct facts, output as many well-grounded pairs as possible (at least one if the excerpts are on-topic).
- Use clear exam-focused wording. Keep backs under about 3 sentences when possible."""


def retrieve_syllabus_context(topic: str, level: str, top_n: int = 10) -> List[str]:
    """
    Embed topic query(ies), search LanceDB, optional rerank, return top chunk texts. No LLM answer step.
    """
    if parse_student_level(level) is None:
        return []
    retrieve_k = max(5, _int_env("RAG_RETRIEVE_K", 24))
    level_penalty = _float_env("RAG_LEVEL_PENALTY", 0.15)
    rrf_k = max(1, _int_env("RAG_RRF_K", 60))
    hybrid_rrf = _truthy("RAG_ENABLE_HYBRID_RRF", "1")
    enable_rerank = _truthy("RAG_ENABLE_RERANK", "1")
    two_stage_min = max(1, _int_env("RAG_TWO_STAGE_MIN_ROWS", 3))

    level_mode_env = os.environ.get("RAG_LEVEL_MODE", "auto").lower().strip()
    use_two_stage = level_mode_env == "auto"
    level_mode = "adjacent" if level_mode_env in ("soft", "ceiling", "adjacent") else "strict"

    from embeddings import EmbeddingService
    from rerank import RerankerService

    embedder = EmbeddingService()
    lancedb = LanceDBClient()
    api_key = os.environ.get("GEMINI_API_KEY")
    rewrite_client = _llm_client(api_key) if api_key else None
    rewrite = _rewrite_query_for_curriculum(rewrite_client, topic, level or "")
    gate_rank = cognitive_gate_ceiling(validate_cognitive(rewrite.get("cognitive_demand")))
    need_llm_early = bool(api_key) and (
        _truthy("RAG_ENABLE_MQE", "0") or _truthy("RAG_ENABLE_HYDE", "0")
    )
    mqe_client = _llm_client(api_key) if need_llm_early else None
    retrieval_queries = _collect_retrieval_queries(mqe_client, rewrite["query"], level or "")

    merged: List[dict] = []
    for q in retrieval_queries:
        rows = _retrieve_for_vector(
            lancedb=lancedb,
            embedder=embedder,
            query_text=q,
            original_question=rewrite["query"],
            level=level or None,
            retrieve_k=retrieve_k,
            level_mode=level_mode,
            level_penalty=level_penalty,
            hybrid_rrf=hybrid_rrf,
            rrf_k=rrf_k,
            two_stage_min=two_stage_min,
            use_two_stage=use_two_stage,
            gate_topic=rewrite.get("topic") or None,
            gate_subtopic=rewrite.get("subtopic") or None,
            gate_cognitive_rank=gate_rank,
        )
        merged.extend(rows)

    merged = _dedupe_chunks_by_id(merged)
    student_tier = parse_student_level(level)
    if student_tier is not None:
        merged = [c for c in merged if not is_above(c.get("tier"), student_tier)]
    take_n = max(1, top_n)
    if enable_rerank and merged:
        reranker = RerankerService()
        merged = reranker.rerank(topic, merged, top_n=take_n)
    else:
        merged = merged[:take_n]
    if student_tier is not None:
        merged = [c for c in merged if not is_above(c.get("tier"), student_tier)]

    return [c.get("text", "") for c in merged if c.get("text")]


def _parse_cards_from_llm(raw: str) -> List[dict]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    data: Any = json.loads(text)
    if isinstance(data, dict) and "cards" in data:
        items = data["cards"]
    elif isinstance(data, list):
        items = data
    else:
        items = []
    out: List[dict] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        front = item.get("front")
        back = item.get("back")
        if isinstance(front, str) and isinstance(back, str):
            f, b = front.strip(), back.strip()
            if f and b:
                out.append({"front": f, "back": b})
    return out


def _verify_cards_grounded(
    client: OpenAI,
    chunk_texts: List[str],
    cards: List[dict],
) -> Tuple[List[dict], int]:
    """
    Return (supported_cards, dropped_count) by checking each card against source excerpts.
    """
    if not cards:
        return [], 0
    if not chunk_texts:
        return [], len(cards)

    preview = "\n---\n".join(t[:1400] for t in chunk_texts[:6])
    card_payload = [{"index": i, "front": c["front"], "back": c["back"]} for i, c in enumerate(cards)]
    request_messages = [
        {
            "role": "user",
            "content": (
                "You are validating flashcards for factual grounding.\n\n"
                f"Syllabus excerpts:\n{preview}\n\n"
                f"Flashcards to verify:\n{json.dumps(card_payload, ensure_ascii=False)}\n\n"
                "For each card, decide if the front/back pair is fully supported by the excerpts.\n"
                "Return ONLY JSON with this shape:\n"
                '{"verdicts":[{"index":0,"supported":true,"reason":"short"}]}\n'
                "Rules:\n"
                "- supported=true only if both question and answer are grounded in excerpts.\n"
                "- If missing or uncertain evidence, supported=false.\n"
                "- Keep reasons short."
            ),
        }
    ]
    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(1200),
            response_format={"type": "json_object"},
        )
    except Exception:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=request_messages,
            temperature=0.0,
            max_tokens=_max_tokens(1200),
        )

    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```\s*$", "", raw)
    data = json.loads(raw)
    verdicts = data.get("verdicts", []) if isinstance(data, dict) else []
    supported_idx = {
        v.get("index")
        for v in verdicts
        if isinstance(v, dict)
        and isinstance(v.get("index"), int)
        and v.get("supported") is True
    }
    supported_cards = [c for i, c in enumerate(cards) if i in supported_idx]
    dropped_count = len(cards) - len(supported_cards)
    return supported_cards, dropped_count


def generate_study_cards(
    topic: str,
    level: str,
    num_cards: int = 10,
) -> Tuple[List[dict], Optional[str]]:
    """
    Retrieve syllabus chunks for topic/level, then ask Gemini for JSON flashcards.
    Returns (cards as {front, back} dicts, optional warning message).
    """
    chunk_texts = retrieve_syllabus_context(topic, level or "", top_n=10)
    if not chunk_texts:
        return [], "No relevant syllabus excerpts were found for this topic."

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = _llm_client(api_key)
    enable_card_sanity = _truthy("RAG_ENABLE_CARD_SANITY", "1")
    min_grounded = max(1, _int_env("RAG_CARD_MIN_GROUNDED", 3))

    if enable_card_sanity:
        relevance = _grade_relevance(
            client,
            f"Generate {level or 'general'} flashcards for topic: {topic}",
            chunk_texts,
            level=level,
            student_tier=parse_student_level(level),
        )
        if relevance != "relevant":
            return [], (
                "Retrieved syllabus excerpts were not reliable enough for grounded flashcards. "
                "Try a more specific topic or verify indexing for this level."
            )

    context = "\n\n---\n\n".join(chunk_texts)
    user_content = (
        f"Exam level: {level or 'unknown'}\n"
        f"Topic to master: {topic}\n\n"
        f"Syllabus excerpts (use ONLY these):\n{context}"
    )
    system = STUDY_CARDS_SYSTEM.format(num_cards=num_cards)

    base_messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]

    def _one_completion() -> str:
        try:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=base_messages,
                temperature=0.2,
                max_tokens=_max_tokens(4096),
                response_format={"type": "json_object"},
            )
        except Exception:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                messages=base_messages,
                temperature=0.2,
                max_tokens=_max_tokens(4096),
            )
        return (resp.choices[0].message.content or "").strip()

    raw = _one_completion()
    cards: List[dict] = []
    try:
        cards = _parse_cards_from_llm(raw)
    except json.JSONDecodeError:
        raw2 = _one_completion()
        try:
            cards = _parse_cards_from_llm(raw2)
        except json.JSONDecodeError:
            raise RuntimeError("Model returned invalid JSON for flashcards") from None

    if not cards:
        return [], "Could not extract flashcards from the model response. Try another topic."

    cap = max(1, num_cards)
    cards = cards[:cap]

    if enable_card_sanity:
        try:
            cards, dropped = _verify_cards_grounded(client, chunk_texts, cards)
        except Exception as e:
            return [], f"Card sanity check failed: {e}"
        if len(cards) < min_grounded:
            return [], (
                f"Only {len(cards)} cards passed grounding checks (minimum {min_grounded}). "
                "Try a narrower topic or add more indexed syllabus content."
            )
        if dropped > 0:
            return cards, f"{dropped} unsupported card(s) were removed by grounding checks."

    return cards, None


def query_rag(
    question: str,
    level: str,
    history: Optional[List[dict]] = None,
) -> str:
    answer, _ = query_rag_detailed(question, level, history)
    return answer


def query_rag_detailed(
    question: str,
    level: str,
    history: Optional[List[dict]] = None,
) -> Tuple[str, dict]:
    """
    Embed question(s), search LanceDB, rerank, judge, generate, verify.
    """
    global LAST_TRACE
    student_tier = parse_student_level(level)
    if student_tier is None:
        LAST_TRACE = {"error": "invalid_level"}
        return SET_LEVEL_REPLY, LAST_TRACE

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        LAST_TRACE = {"error": "missing_gemini_key"}
        return "Error: GEMINI_API_KEY is not set. Add it to your .env file.", LAST_TRACE

    retrieve_k = max(5, _int_env("RAG_RETRIEVE_K", 24))
    context_k = max(1, _int_env("RAG_CONTEXT_K", 5))
    level_penalty = _float_env("RAG_LEVEL_PENALTY", 0.15)
    rrf_k = max(1, _int_env("RAG_RRF_K", 60))
    hybrid_rrf = _truthy("RAG_ENABLE_HYBRID_RRF", "1")
    enable_rerank = _truthy("RAG_ENABLE_RERANK", "1")
    enable_crag = _truthy("RAG_ENABLE_CRAG", "1")
    enable_verify = _truthy("RAG_ENABLE_ANSWER_VERIFY", "1")
    two_stage_min = max(1, _int_env("RAG_TWO_STAGE_MIN_ROWS", 3))

    level_mode_env = os.environ.get("RAG_LEVEL_MODE", "auto").lower().strip()
    use_two_stage = level_mode_env == "auto"
    level_mode = "adjacent" if level_mode_env in ("soft", "ceiling", "adjacent") else "strict"

    trace: dict = {
        "question": question,
        "level": level,
        "student_tier": student_tier,
        "configuration": {
            "generator_model": LLM_MODEL,
            "embedding_model": os.environ.get(
                "RAG_EMBEDDING_MODEL", "BAAI/bge-m3"
            ),
            "embedding_revision": os.environ.get("RAG_EMBEDDING_REVISION"),
            "reranker_model": os.environ.get(
                "RAG_RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"
            ),
            "reranker_revision": os.environ.get("RAG_RERANKER_REVISION"),
            "retrieve_k": retrieve_k,
            "context_k": context_k,
            "rrf_k": rrf_k,
            "hybrid_rrf": hybrid_rrf,
            "rerank": enable_rerank,
            "curriculum_judge": enable_crag,
            "answer_verifier": enable_verify,
            "level_mode": level_mode_env,
            "two_stage_min_rows": two_stage_min,
            "generation_temperature": _float_env(
                "RAG_GENERATION_TEMPERATURE", 0.7
            ),
            "seed": os.environ.get("RAG_SEED") or None,
        },
    }

    try:
        client = _llm_client(api_key)
        domain = question_domain(question)
        if domain == "unsure":
            domain = _classify_domain(client, question)
        trace["domain"] = domain
        # Computer science, and anything that is not dance, never reaches the answer model.
        if domain != "dance":
            trace["answer_source"] = "refused"
            LAST_TRACE = trace
            return NO_MATERIAL_REPLY, LAST_TRACE

        from embeddings import EmbeddingService
        from rerank import RerankerService

        embedder = EmbeddingService()
        lancedb = LanceDBClient()

        rewrite = _rewrite_query_for_curriculum(client, question, level or "")
        gate_rank = cognitive_gate_ceiling(validate_cognitive(rewrite.get("cognitive_demand")))
        gate_topic = rewrite.get("topic") or None
        gate_subtopic = rewrite.get("subtopic") or None
        trace["rewrite"] = rewrite
        trace["gate_predicate"] = curriculum_predicate(
            student_tier,
            relaxed=False,
            cognitive_rank=gate_rank,
            topic=gate_topic,
            subtopic=gate_subtopic,
        )

        need_llm_early = _truthy("RAG_ENABLE_MQE", "0") or _truthy("RAG_ENABLE_HYDE", "0")
        retrieval_queries = _collect_retrieval_queries(
            client if need_llm_early else None, rewrite["query"], level or ""
        )

        merged: List[dict] = []
        for q in retrieval_queries:
            rows = _retrieve_for_vector(
                lancedb=lancedb,
                embedder=embedder,
                query_text=q,
                original_question=rewrite["query"],
                level=level,
                retrieve_k=retrieve_k,
                level_mode=level_mode,
                level_penalty=level_penalty,
                hybrid_rrf=hybrid_rrf,
                rrf_k=rrf_k,
                two_stage_min=two_stage_min,
                use_two_stage=use_two_stage,
                gate_topic=gate_topic,
                gate_subtopic=gate_subtopic,
                gate_cognitive_rank=gate_rank,
            )
            merged.extend(rows)

        merged = _dedupe_chunks_by_id(merged)
        allowed = permitted_tiers(student_tier, relaxed=use_two_stage or level_mode == "adjacent")
        merged = [c for c in merged if _tier_in(c, allowed)]

        if enable_rerank and merged:
            reranker = RerankerService()
            merged = reranker.rerank(question, merged, top_n=context_k)
        else:
            merged = merged[:context_k]
        merged = [c for c in merged if _tier_in(c, allowed)]

        def _reretrieve(
            query_text: str,
            adjacent: bool,
            use_topic: bool = True,
            earlier: bool = False,
        ) -> List[dict]:
            vec = embedder.embed(query_text)
            broad_k = min(retrieve_k * 2, 48)
            topic_kw = dict(
                gate_topic=gate_topic if use_topic else None,
                gate_subtopic=gate_subtopic if use_topic else None,
            )
            if earlier:
                rows = lancedb.query(
                    vector=vec,
                    level=level,
                    retrieve_k=broad_k,
                    level_mode="earlier",
                    hybrid_rrf=hybrid_rrf,
                    rrf_k=rrf_k,
                    question_text=query_text,
                )
                mode_allowed = earlier_tiers(student_tier)
                top_n = max(context_k, 8)
            elif adjacent:
                rows = lancedb.query(
                    vector=vec,
                    level=level,
                    retrieve_k=broad_k,
                    level_mode="adjacent",
                    hybrid_rrf=hybrid_rrf,
                    rrf_k=rrf_k,
                    question_text=query_text,
                    gate_cognitive_rank=gate_rank,
                    **topic_kw,
                )
            else:
                rows, _ = lancedb.query_two_stage(
                    vector=vec,
                    level=level,
                    retrieve_k=broad_k,
                    hybrid_rrf=hybrid_rrf,
                    rrf_k=rrf_k,
                    question_text=query_text,
                    min_rows=two_stage_min,
                    gate_cognitive_rank=gate_rank,
                    allow_adjacent=False,
                    **topic_kw,
                )
                mode_allowed = permitted_tiers(student_tier, relaxed=False)
                top_n = context_k
            if not earlier and adjacent:
                mode_allowed = permitted_tiers(student_tier, relaxed=True)
                top_n = context_k
            rows = _dedupe_chunks_by_id([c for c in rows if _tier_in(c, mode_allowed)])
            if enable_rerank and rows:
                reranker = RerankerService()
                rows = reranker.rerank(question, rows, top_n=top_n)
            else:
                rows = rows[:top_n]
            return [c for c in rows if _tier_in(c, mode_allowed)]

        def _judge(rows: List[dict]) -> Tuple[str, dict]:
            g, r = judge_curriculum_evidence(
                client, question, rows, level=level, student_tier=student_tier
            )
            judge_steps.append(g)
            return g, r

        judge_steps: List[str] = []
        simplify = False
        earlier_fallback = False
        grade = "ALIGNED"
        reasons: dict = {}
        if enable_crag:
            grade, reasons = _judge(merged)
            if grade == "AMBIGUOUS":
                merged = _reretrieve(rewrite["query"], adjacent=False)
                grade, reasons = _judge(merged)
            elif grade == "IRRELEVANT":
                # Corrective pass: original wording, no topic narrowing.
                merged = _reretrieve(question, adjacent=False, use_topic=False)
                grade, reasons = _judge(merged)
            # Upper exams often store question papers, not the lesson. When those
            # pages do not answer, read the earlier exams where the topic is taught.
            if student_tier >= 3 and grade != "ALIGNED" and earlier_tiers(student_tier):
                earlier_rows = _reretrieve(question, adjacent=False, earlier=True)
                if earlier_rows:
                    earlier_grade, earlier_reasons = _judge(earlier_rows)
                    if earlier_grade in ("ALIGNED", "AMBIGUOUS"):
                        judge_steps.append("EARLIER_FALLBACK")
                        merged = earlier_rows
                        grade = "ALIGNED"
                        reasons = earlier_reasons
                        earlier_fallback = True
            if not earlier_fallback and grade in ("ADVANCED", "IRRELEVANT"):
                # Adjacent excerpts can still ground an answer. Otherwise a dance
                # question is answered from knowledge at this student's length.
                adj = _reretrieve(rewrite["query"], adjacent=True)
                has_above = any(is_above(c.get("tier"), student_tier) for c in adj)
                if grade == "IRRELEVANT" and not has_above:
                    judge_steps.append("UNGROUNDED")
                elif not adj or not _can_simplify_advanced(client, question, adj, level, student_tier):
                    judge_steps.append("ADJACENT_REJECTED")
                else:
                    judge_steps.append("ADJACENT_APPROVED")
                    merged = adj
                    simplify = has_above
                    grade = "ALIGNED_SIMPLIFIED" if simplify else "ALIGNED"

        if not simplify:
            merged = [c for c in merged if not is_above(c.get("tier"), student_tier)]
        chunk_texts = [c.get("text", "") for c in merged if c.get("text")]
        trace["gate_predicates"] = list(lancedb.last_predicates)
        trace["judge"] = grade
        trace["judge_steps"] = judge_steps
        trace["earlier_fallback"] = earlier_fallback
        trace["reasons"] = reasons
        trace["retrieved"] = [
            {
                "id": c.get("id"),
                "tier": c.get("tier"),
                "level": c.get("level"),
                "topic": c.get("topic"),
                "cognitive_demand": c.get("cognitive_demand"),
            }
            for c in merged
        ]
        grounded = bool(chunk_texts) and grade in ("ALIGNED", "ALIGNED_SIMPLIFIED", "AMBIGUOUS")
        if decide_route(domain, grounded) != "corpus":
            answer, source = answer_from_route(
                client,
                question,
                level,
                student_tier,
                has_grounded_chunks=False,
                history=history,
                domain=domain,
            )
            trace["answer_source"] = source
            LAST_TRACE = trace
            return answer, LAST_TRACE

        context_section = "Context:\n" + "\n\n".join(chunk_texts)

        system_prompt = _system_prompt_for_level(
            level, student_tier, earlier=earlier_fallback
        )
        if simplify:
            system_prompt += (
                " Adjacent-level excerpts were approved only for simplification. "
                "Rewrite them at this student's exam level. Do not quote advanced repertoire."
            )
        messages = [{"role": "system", "content": f"{system_prompt}\n\n{context_section}"}]

        if history:
            for msg in history[-6:]:
                messages.append({"role": msg["role"], "content": msg["content"]})

        messages.append({"role": "user", "content": question})

        answer, verdict = _generate_with_critic(
            client,
            messages,
            question,
            chunk_texts,
            level,
            system_prompt,
            context_section,
            enable_verify,
            max_tokens=_level_max_tokens(student_tier),
            keep_dance_answer=True,
        )
        if answer == NO_MATERIAL_REPLY:
            answer = _knowledge_fallback_answer(
                client, question, level, student_tier, history
            )
            trace["answer_source"] = "llm_fallback"
        else:
            trace["answer_source"] = "corpus"
        trace["critic"] = verdict
        LAST_TRACE = trace
        return answer, trace

    except Exception as e:
        LAST_TRACE = {**trace, "error": str(e)}
        return f"Error generating response: {str(e)}", LAST_TRACE


def _tier_in(chunk: dict, allowed) -> bool:
    raw = chunk.get("tier")
    try:
        return int(raw) in allowed
    except (TypeError, ValueError):
        return False
