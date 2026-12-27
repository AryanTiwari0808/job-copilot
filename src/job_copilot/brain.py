"""The one place that talks to a language model.

A Brain answers one question: given a system prompt and a user prompt, fill this schema.
`GeminiBrain` (the default) asks Gemini and `ClaudeBrain` asks Claude. `DemoBrain` (demo.py) works
offline with fixed rules.
"""

from __future__ import annotations

import json
import os
from typing import Literal, Protocol, TypeVar

import anthropic
import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from .config import Settings
from .errors import BrainError

T = TypeVar("T", bound=BaseModel)
Effort = Literal["low", "medium", "high"]

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept a server-side fallback when a safety classifier declines by mistake.
_WITH_FALLBACK = (
    "claude-opus-5-6",
    "claude-opus-5-5",
    "claude-sonnet-5-6",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
)
_NO_KEY = (
    "No Claude credentials found. Set ANTHROPIC_API_KEY in .env, "
    "or set COPILOT_BRAIN=demo to try the tool offline."
)


class Brain(Protocol):
    name: str

    def ask(self, system: str, prompt: str, schema: type[T], effort: Effort = "medium") -> T: ...


class GeminiBrain:
    name = "gemini"

    def __init__(self, model: str, client: genai.Client | None = None):
        self.model = model
        if client is None:
            key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not key:
                raise BrainError(
                    "No Gemini key found. Set GEMINI_API_KEY in .env, "
                    "or set COPILOT_BRAIN=demo to try the tool offline."
                )
            options = genai_types.HttpOptions(
                timeout=180_000,  # milliseconds
                retry_options=genai_types.HttpRetryOptions(attempts=3),
            )
            client = genai.Client(api_key=key, http_options=options)
        self.client = client

    def ask(self, system: str, prompt: str, schema: type[T], effort: Effort = "medium") -> T:
        shape = schema.model_json_schema()
        # Ask for every field, so a missing one is an explicit null and not an oversight.
        shape["required"] = list(shape["properties"])
        config = genai_types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=shape,
        )
        if not self.model.startswith(("gemini-2", "gemini-1")):  # thinking levels came with 3
            level = genai_types.ThinkingLevel(effort.upper())
            config.thinking_config = genai_types.ThinkingConfig(thinking_level=level)
        try:
            response = self.client.models.generate_content(
                model=self.model, contents=prompt, config=config
            )
        except genai_errors.APIError as err:
            raise BrainError(self._explain(err)) from err
        except httpx.HTTPError as err:
            raise BrainError("Could not reach Gemini. Check your connection.") from err
        reason = response.candidates[0].finish_reason if response.candidates else None
        if reason != genai_types.FinishReason.STOP or not response.text:
            shown = reason.value if reason else "blocked"
            raise BrainError(f"Gemini gave no usable answer ({shown}). Try again.")
        try:
            return schema.model_validate_json(response.text)
        except ValidationError as err:
            raise BrainError("Gemini's answer was malformed. Try again.") from err

    def _explain(self, err: genai_errors.APIError) -> str:
        if err.code in (401, 403) or "api key" in (err.message or "").lower():
            return "Gemini rejected the API key. Check GEMINI_API_KEY."
        if err.code == 404:
            return f"Model '{self.model}' was not found. Check COPILOT_MODEL."
        if err.code == 429:
            return "Gemini's rate limit was reached. Wait a minute; free keys also have daily caps."
        return f"Gemini returned an error ({err.code}): {err.message}"


class ClaudeBrain:
    name = "claude"

    def __init__(self, model: str, client: anthropic.Anthropic | None = None):
        self.model = model
        try:
            self.client = client or anthropic.Anthropic()
        except anthropic.AnthropicError as err:
            raise BrainError(_NO_KEY) from err

    def ask(self, system: str, prompt: str, schema: type[T], effort: Effort = "medium") -> T:
        extra = {}
        if self.model in _WITH_FALLBACK:
            extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": effort},
                output_format=schema,
                **extra,
            )
        except (ValidationError, json.JSONDecodeError) as err:
            raise BrainError("Claude's answer was cut off or malformed. Try again.") from err
        except anthropic.AuthenticationError as err:
            raise BrainError("Claude rejected the API key. Check ANTHROPIC_API_KEY.") from err
        except anthropic.NotFoundError as err:
            raise BrainError(f"Model '{self.model}' was not found. Check COPILOT_MODEL.") from err
        except anthropic.RateLimitError as err:
            raise BrainError("Claude's rate limit was reached. Wait a minute, then retry.") from err
        except anthropic.APIStatusError as err:
            raise BrainError(
                f"Claude returned an error ({err.status_code}): {err.message}"
            ) from err
        except anthropic.APIConnectionError as err:
            raise BrainError("Could not reach Claude. Check your connection.") from err
        except (anthropic.AnthropicError, TypeError) as err:
            # The SDK reports missing credentials only when the first request is built.
            if "auth" in str(err).lower() or "credential" in str(err).lower():
                raise BrainError(_NO_KEY) from err
            raise
        if response.stop_reason == "refusal":
            raise BrainError("Claude declined this request.")
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise BrainError(f"Claude gave no usable answer ({response.stop_reason}). Try again.")
        return response.parsed_output


def get_brain(settings: Settings) -> Brain:
    if settings.brain == "demo":
        from .demo import DemoBrain

        return DemoBrain()
    if settings.brain == "claude":
        return ClaudeBrain(settings.model)
    return GeminiBrain(settings.model)
