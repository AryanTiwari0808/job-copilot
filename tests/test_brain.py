import pytest

from copilot.brain import BrainError
from copilot.brain.fake import FakeBrain
from copilot.brain.gemini import GeminiBrain
from copilot.models import DemoFit

GOOD = '{"score": 80, "reason": "Python match"}'


def test_ask_returns_validated_model():
    assert FakeBrain(GOOD).ask("Score it", DemoFit) == DemoFit(score=80, reason="Python match")


def test_ask_accepts_a_code_fence():
    assert FakeBrain(f"```json\n{GOOD}\n```").ask("Score it", DemoFit).score == 80


def test_ask_retries_once_and_says_what_was_wrong():
    brain = FakeBrain('{"score": 900, "reason": "x"}', GOOD)
    assert brain.ask("Score it", DemoFit).score == 80
    assert "less than or equal to 100" in str(brain.prompts[1])


def test_ask_gives_up_after_two_bad_answers():
    with pytest.raises(BrainError, match="after 2 tries"):
        FakeBrain("nope", "still nope").ask("Score it", DemoFit)


def test_gemini_without_a_key_explains_the_fix():
    with pytest.raises(BrainError, match="GEMINI_API_KEY"):
        GeminiBrain().llm


def test_default_model_loads(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert GeminiBrain().llm.model == "gemini-3.8-flash"


def test_model_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("COPILOT_MODEL", "gemini/gemini-other")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert GeminiBrain().llm.model == "gemini-other"


def test_unknown_model_is_reported(monkeypatch):
    monkeypatch.setenv("COPILOT_MODEL", "nobody/nothing")
    with pytest.raises(BrainError, match="nobody/nothing"):
        GeminiBrain().llm
