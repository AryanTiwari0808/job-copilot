"""What we send to Claude and how its answers are handled, over a fake transport."""

from __future__ import annotations

import json

import anthropic
import httpx2
import pytest

from job_copilot.brain import ClaudeBrain, get_brain
from job_copilot.config import Settings
from job_copilot.errors import BrainError
from job_copilot.models import EmailPart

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
