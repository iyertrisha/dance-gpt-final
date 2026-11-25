"""Dance fallback versus computer-science refusal. No network and no LanceDB."""

import sys
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from rag import (  # noqa: E402
    LLM_MODEL,
    NO_MATERIAL_REPLY,
    answer_from_route,
    decide_route,
    question_domain,
)


class _Msg:
    def __init__(self, content: str):
        self.content = content


class _Choice:
    def __init__(self, content: str):
        self.message = _Msg(content)


class _Resp:
    def __init__(self, content: str):
        self.choices = [_Choice(content)]


class FakeCompletions:
    def __init__(self, sequence):
        self.sequence = list(sequence)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.sequence:
            raise AssertionError("unexpected extra completion")
        return _Resp(self.sequence.pop(0))


class FakeClient:
    def __init__(self, sequence):
        completions = FakeCompletions(sequence)
        self.chat = type("Chat", (), {"completions": completions})()
        self.completions = completions


def test_arangetram_is_dance_and_uses_the_fallback():
    assert question_domain("What is an arangetram?") == "dance"
    assert decide_route("dance", False) == "llm_fallback"
    client = FakeClient(["An arangetram is a debut solo Bharatanatyam performance."])
    answer, source = answer_from_route(
        client,
        "What is an arangetram?",
        "Junior",
        2,
        has_grounded_chunks=False,
    )
    assert source == "llm_fallback"
    assert answer != NO_MATERIAL_REPLY
    assert "arangetram" in answer.lower()
    assert len(client.completions.calls) == 1
    call = client.completions.calls[0]
    assert call["model"] == LLM_MODEL
    assert call["max_tokens"] == 220
    assert "2–4 sentences" in call["messages"][0]["content"]
    assert "do not cover" in call["messages"][0]["content"].lower()


def test_python_question_is_refused_without_calling_the_model():
    assert question_domain("How do I reverse a Python list?") == "cs"
    assert question_domain("Write a Python function to list adavus") == "cs"
    client = FakeClient(["this should not be used"])
    answer, source = answer_from_route(
        client,
        "How do I reverse a Python list?",
        "Junior",
        2,
        has_grounded_chunks=False,
    )
    assert source == "refused"
    assert answer == NO_MATERIAL_REPLY
    assert client.completions.calls == []


def test_advanced_dance_question_still_answers():
    assert question_domain("Explain sanchari bhavas.") == "dance"
    assert decide_route("dance", False) == "llm_fallback"
    assert decide_route("cs", True) == "refused"
    assert decide_route("other", False) == "refused"
    client = FakeClient(["Sanchari bhava is a passing emotional shade in abhinaya."])
    answer, source = answer_from_route(
        client,
        "Explain sanchari bhavas.",
        "Preliminary",
        1,
        has_grounded_chunks=False,
        domain="dance",
    )
    assert source == "llm_fallback"
    assert answer != NO_MATERIAL_REPLY
    assert "sanchari" in answer.lower()


def test_senior_fallback_asks_for_a_long_answer():
    client = FakeClient(["An arangetram is a debut solo performance, explained in full."])
    answer, source = answer_from_route(
        client,
        "What is an arangetram?",
        "Senior",
        4,
        has_grounded_chunks=False,
    )
    assert source == "llm_fallback"
    assert answer != NO_MATERIAL_REPLY
    call = client.completions.calls[0]
    assert call["max_tokens"] == 900
    prompt = call["messages"][0]["content"]
    assert "elaborate" in prompt
    assert "several paragraphs" in prompt
