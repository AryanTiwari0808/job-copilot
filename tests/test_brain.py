"""What we send to Gemini and Claude and how its answers are handled, over a fake transport."""

from __future__ import annotations

import json

import anthropic
import httpx
import httpx2
import pytest
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from job_copilot import brain as brain_module
from job_copilot.brain import ClaudeBrain, GeminiBrain, get_brain
from job_copilot.config import Settings, load_settings
from job_copilot.errors import BrainError
from job_copilot.models import EmailPart, JobFields

ANSWER = {"subject": "Hi", "body": "Hello"}


def brain(status=200, text=json.dumps(ANSWER), stop="end_turn", model="claude-opus-5-6"):
    seen = []

    def answer(request):
        seen.append(request)
        if status != 200:
            error = {"type": "error", "error": {"type": "x", "message": "nope"}}
            return httpx2.Response(status, json=error)
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": text}] if text else [],
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(200, json=message)

    http = httpx2.Client(transport=httpx2.MockTransport(answer))
    client = anthropic.Anthropic(api_key="test", http_client=http, max_retries=0)
    return ClaudeBrain(model, client), seen


def test_request_and_answer():
    claude, seen = brain()
    assert claude.ask("sys", "user", EmailPart, effort="low") == EmailPart(**ANSWER)
    body = json.loads(seen[0].content)
    assert body["model"] == "claude-opus-5-6" and body["fallbacks"] == "default"
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert not {"temperature", "tool_choice", "thinking"} & body.keys()
    assert "server-side-fallback" in seen[0].headers["anthropic-beta"]


def test_models_without_fallback_support_do_not_get_it():
    claude, seen = brain(model="claude-haiku-5-5")
    claude.ask("s", "u", EmailPart)
    assert "fallbacks" not in json.loads(seen[0].content)


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ({"status": 401}, "API key"),
        ({"status": 404}, "COPILOT_MODEL"),
        ({"status": 429}, "rate limit"),
        ({"status": 500}, "500"),
        ({"text": '{"subject": "H', "stop": "max_tokens"}, "cut off"),
        ({"text": "", "stop": "refusal"}, "declined"),
        ({"stop": "schema_enforcement_failed"}, "no usable answer"),
    ],
)
def test_failures_become_readable_errors(setup, message):
    with pytest.raises(BrainError, match=message):
        brain(**setup)[0].ask("s", "u", EmailPart)


@pytest.mark.parametrize("key", [None, ""])
def test_missing_key_explains_what_to_do(key, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    if key is not None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    with pytest.raises(BrainError, match="ANTHROPIC_API_KEY"):
        get_brain(Settings(tmp_path, "claude", "claude-opus-5-6")).ask("s", "u", EmailPart)


def gemini(status=200, text=json.dumps(ANSWER), finish="STOP", model="gemini-3.8-flash"):
    seen = []

    def answer(request):
        seen.append(request)
        if status != 200:
            return httpx.Response(status, json={"error": {"code": status, "message": "nope"}})
        content = {"role": "model", "parts": [{"text": text}] if text else []}
        candidates = [{"content": content, "finishReason": finish}] if finish else []
        return httpx.Response(200, json={"candidates": candidates})

    options = types.HttpOptions(
        httpx_client=httpx.Client(transport=httpx.MockTransport(answer)),
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    return GeminiBrain(model, genai.Client(api_key="test", http_options=options)), seen


def test_gemini_is_the_default(monkeypatch):
    monkeypatch.delenv("COPILOT_BRAIN")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    settings = load_settings()
    assert settings.model == "gemini-3.8-flash"
    assert isinstance(get_brain(settings), GeminiBrain)


def test_gemini_request_and_answer():
    brain, seen = gemini()
    assert brain.ask("sys", "user", EmailPart, effort="low") == EmailPart(**ANSWER)
    assert "gemini-3.8-flash:generateContent" in str(seen[0].url)
    body = json.loads(seen[0].content)
    assert body["systemInstruction"]["parts"][0]["text"] == "sys"
    config = body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["thinkingConfig"] == {"thinking_level": "LOW"}


def test_gemini_is_asked_for_every_field():
    brain, seen = gemini(text='{"title": "Dev", "company": "Acme", "salary": null}')
    assert brain.ask("s", "u", JobFields).title == "Dev"
    shape = json.loads(seen[0].content)["generationConfig"]["responseJsonSchema"]
    assert set(shape["required"]) == set(JobFields.model_fields)


def test_older_gemini_models_get_no_thinking_level():
    brain, seen = gemini(model="gemini-2.5-flash")
    brain.ask("s", "u", EmailPart)
    assert "thinkingConfig" not in json.loads(seen[0].content)["generationConfig"]


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ({"status": 403}, "GEMINI_API_KEY"),
        ({"status": 404}, "COPILOT_MODEL"),
        ({"status": 429}, "rate limit"),
        ({"status": 500}, "500"),
        ({"text": '{"subject": 1}'}, "malformed"),
        ({"text": '{"subj', "finish": "MAX_TOKENS"}, "MAX_TOKENS"),
        ({"text": "", "finish": "SAFETY"}, "SAFETY"),
        ({"finish": None}, "blocked"),
    ],
)
def test_gemini_failures_become_readable_errors(setup, message):
    with pytest.raises(BrainError, match=message):
        gemini(**setup)[0].ask("s", "u", EmailPart)


class _Flaky:
    """Stands in for the SDK client: raises or returns each given thing in turn."""

    def __init__(self, *problems):
        self.models, self.problems, self.used = self, list(problems), []

    def generate_content(self, model, **kwargs):
        self.used.append(model)
        problem = self.problems.pop(0)
        if isinstance(problem, Exception):
            raise problem
        return problem


def _answer():
    content = types.Content(parts=[types.Part(text=json.dumps(ANSWER))])
    candidate = types.Candidate(content=content, finish_reason="STOP")
    return types.GenerateContentResponse(candidates=[candidate])


def _error(status):
    kind = genai_errors.ServerError if status >= 500 else genai_errors.ClientError
    return kind(status, {"error": {"message": "nope"}})


MAIN, FIRST, SECOND = "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"
SLOW, BUSY, LIMIT = httpx2.ReadTimeout("slow"), _error(503), _error(429)


@pytest.mark.parametrize(
    ("problems", "used"),
    [
        ([], [MAIN]),
        ([BUSY], [MAIN, MAIN]),
        ([SLOW, httpx.ReadTimeout("slow")], [MAIN, MAIN, FIRST]),
        ([SLOW, BUSY, SLOW], [MAIN, MAIN, FIRST, SECOND]),
        ([json.JSONDecodeError("bad", "", 0)], [MAIN, MAIN]),
        ([LIMIT], [MAIN, FIRST]),  # limits are per model, so the same one is not asked again
        ([BUSY, BUSY, _error(404)], [MAIN, MAIN, FIRST, SECOND]),  # a retired fallback
    ],
)
def test_two_failures_in_a_row_move_to_other_models(problems, used):
    client = _Flaky(*problems, _answer())
    assert GeminiBrain(MAIN, client).ask("s", "u", EmailPart) == EmailPart(**ANSWER)
    assert client.used == used


@pytest.mark.parametrize(
    ("problem", "tries", "message"),
    [
        (SLOW, 4, "within 30 seconds. Gave up after 4 tries"),
        (BUSY, 4, "overloaded"),
        (LIMIT, 3, "rate limit"),
        (httpx2.ConnectError("offline"), 2, "connection"),  # other models would not help
        (_error(403), 1, "GEMINI_API_KEY"),
        (_error(404), 1, "COPILOT_MODEL"),
    ],
)
def test_it_gives_up_with_a_clear_message(problem, tries, message, caplog):
    client = _Flaky(*[problem] * 9)
    with pytest.raises(BrainError, match=message):
        GeminiBrain(MAIN, client).ask("s", "u", EmailPart)
    assert len(client.used) == tries
    assert len(caplog.records) == tries - 1  # each new try is announced


def test_a_busy_model_rests_only_after_a_fallback_worked():
    client = _Flaky(BUSY, BUSY, _answer(), _answer(), _answer())
    GeminiBrain(MAIN, client).ask("s", "u", EmailPart)
    GeminiBrain(MAIN, client).ask("s", "u", EmailPart)  # a new Brain, as after a page reload
    assert client.used == [MAIN, MAIN, FIRST, FIRST]

    brain_module._resting.clear()
    failed = _Flaky(*[BUSY] * 4, _answer())
    with pytest.raises(BrainError):
        GeminiBrain(MAIN, failed).ask("s", "u", EmailPart)
    GeminiBrain(MAIN, failed).ask("s", "u", EmailPart)  # "Try again" starts from the top
    assert failed.used[-1] == MAIN


def test_a_fallback_is_never_the_chosen_model():
    for model in (MAIN, FIRST, SECOND, "gemini-3.6-flash"):
        others = GeminiBrain(model, object()).fallbacks
        assert len(others) == 2 and model not in others


def test_missing_gemini_key_explains_what_to_do(tmp_path):
    with pytest.raises(BrainError, match="GEMINI_API_KEY"):
        get_brain(Settings(tmp_path, "gemini", "gemini-3.8-flash"))
