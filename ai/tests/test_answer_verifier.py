"""Answer critic loop with a fake OpenAI client."""

import json
import sys
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from rag import (  # noqa: E402
    NO_MATERIAL_REPLY,
    _generate_with_critic,
    _level_max_tokens,
    _system_prompt_for_level,
    _verify_answer_grounded,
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


def _fail_verdict(**overrides):
    data = {
        "supported": False,
        "correct": False,
        "curriculum_safe": True,
        "reason": "not in excerpts",
    }
    data.update(overrides)
    return json.dumps(data)


def _pass_verdict():
    return json.dumps({
        "supported": True,
        "correct": True,
        "curriculum_safe": True,
        "reason": "ok",
    })


def test_verify_answer_grounded_parses_json():
    client = FakeClient([_fail_verdict()])
    verdict = _verify_answer_grounded(
        client, "What is tala?", ["Tala is rhythm."], "Tala is a fruit.", "Junior"
    )
    assert verdict["supported"] is False
    assert verdict["correct"] is False


def test_verify_answer_grounded_treats_string_false_as_false():
    client = FakeClient([json.dumps({
        "supported": "false",
        "correct": "true",
        "curriculum_safe": "true",
        "reason": "x",
    })])
    verdict = _verify_answer_grounded(
        client, "What is tala?", ["Tala is rhythm."], "Tala is a fruit.", "Junior"
    )
    assert verdict["supported"] is False
    assert verdict["correct"] is True


def test_critic_regenerates_then_refuses():
    client = FakeClient([
        "Tala is a fruit.",
        _fail_verdict(),
        "Tala is still a fruit.",
        _fail_verdict(reason="still unsupported"),
    ])
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "What is tala?"},
    ]
    answer, verdict = _generate_with_critic(
        client,
        messages,
        "What is tala?",
        ["Tala is rhythm."],
        "Junior",
        "sys",
        "Context:\nTala is rhythm.",
        True,
    )
    assert answer == NO_MATERIAL_REPLY
    assert verdict["supported"] is False
    assert len(client.completions.calls) == 4


def test_critic_accepts_after_regenerate():
    client = FakeClient([
        "Tala is a fruit.",
        _fail_verdict(),
        "Tala is rhythm.",
        _pass_verdict(),
    ])
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "What is tala?"},
    ]
    answer, verdict = _generate_with_critic(
        client,
        messages,
        "What is tala?",
        ["Tala is rhythm."],
        "Junior",
        "sys",
        "Context:\nTala is rhythm.",
        True,
    )
    assert answer == "Tala is rhythm."
    assert verdict["correct"] is True


def test_critic_keeps_a_supported_dance_answer_that_ran_long():
    client = FakeClient([
        "A long senior essay about tala.",
        _fail_verdict(supported=True, correct=True, curriculum_safe=False, reason="too long"),
        "Tala is rhythm, in two sentences.",
        _fail_verdict(supported=True, correct=True, curriculum_safe=False, reason="still long"),
    ])
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "What is tala?"},
    ]
    answer, verdict = _generate_with_critic(
        client,
        messages,
        "What is tala?",
        ["Tala is rhythm."],
        "Junior",
        "sys",
        "Context:\nTala is rhythm.",
        True,
        keep_dance_answer=True,
    )
    assert answer == "Tala is rhythm, in two sentences."
    assert verdict["curriculum_safe"] is False
    assert answer != NO_MATERIAL_REPLY


def test_senior_prompt_asks_for_a_full_answer():
    senior = _system_prompt_for_level("Senior", 4, earlier=True)
    junior = _system_prompt_for_level("Junior", 2)
    assert "elaborate" in senior
    assert "several paragraphs" in senior
    assert "earlier Gandharva exams" in senior
    assert "2–4 sentences" in junior
    assert "Be concise" not in junior
    assert _level_max_tokens(1) == 220
    assert _level_max_tokens(2) == 220
    assert _level_max_tokens(3) == 450
    assert _level_max_tokens(4) == 900
