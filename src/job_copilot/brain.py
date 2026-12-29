"""The one place that talks to a language model.

A Brain answers one question: given a system prompt and a user prompt, fill this schema.
`GeminiBrain` (the default) asks Gemini and `ClaudeBrain` asks Claude. `DemoBrain` (demo.py) works
offline with fixed rules.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Literal, Protocol, TypeVar

import anthropic
import httpx
import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from .config import Settings
from .errors import BrainError

log = logging.getLogger("job_copilot")
GEMINI_TIMEOUT = 30  # seconds for one try; healthy answers take far less
# When the chosen model fails twice in a row, the first two of these that differ from it are tried.
GEMINI_FALLBACKS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash")
BUSY_PAUSE = 600  # seconds to stay on the fallbacks before trying the chosen model again
_resting: dict[str, float] = {}  # model: when to try it again; shared, as the page makes new Brains
_BUSY = {408, 500, 502, 503, 504}
_NETWORK_ERRORS = (httpx.HTTPError, httpx2.HTTPError)  # the SDK uses httpx2 when it is installed
_TIMEOUTS = (httpx.TimeoutException, httpx2.TimeoutException)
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
        self.fallbacks = [m for m in GEMINI_FALLBACKS if m != model][:2]
        if client is None:
            key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not key:
                raise BrainError(
                    "No Gemini key found. Set GEMINI_API_KEY in .env, "
                    "or set COPILOT_BRAIN=demo to try the tool offline."
                )
            # The SDK retries silently, so `_generate` does it instead and says so.
            options = genai_types.HttpOptions(
                timeout=GEMINI_TIMEOUT * 1000,
                retry_options=genai_types.HttpRetryOptions(attempts=1),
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
        response = self._generate(prompt, config, effort)
        reason = response.candidates[0].finish_reason if response.candidates else None
        if reason != genai_types.FinishReason.STOP or not response.text:
            shown = reason.value if reason else "blocked"
            raise BrainError(f"Gemini gave no usable answer ({shown}). Try again.")
        try:
            return schema.model_validate_json(response.text)
        except ValidationError as err:
            raise BrainError("Gemini's answer was malformed. Try again.") from err

    def _generate(
        self, prompt: str, config: genai_types.GenerateContentConfig, effort: Effort
    ) -> genai_types.GenerateContentResponse:
        """Try the chosen model twice, then each fallback once. The first answer wins."""
        queue = [self.model] * 2 + self.fallbacks
        if self.fallbacks and time.monotonic() < _resting.get(self.model, 0):
            queue = list(self.fallbacks)
        tried: list[str] = []
        while True:
            model = queue.pop(0)
            tried.append(model)
            config.thinking_config = None
            if not model.startswith(("gemini-2", "gemini-1")):  # thinking levels came with 3
                level = genai_types.ThinkingLevel(effort.upper())
                config.thinking_config = genai_types.ThinkingConfig(thinking_level=level)
            try:
                response = self.client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
                if self.model in tried and model != self.model:
                    _resting[self.model] = time.monotonic() + BUSY_PAUSE
                return response
            except genai_errors.APIError as err:
                problem, cause = self._explain(err, model), err
                missing_fallback = err.code == 404 and model != self.model
                if err.code == 429 or missing_fallback:  # asking this model again cannot help
                    queue = [m for m in queue if m != model]
                elif err.code not in _BUSY:
                    raise BrainError(problem) from err
            except _TIMEOUTS as err:
                problem, cause = f"{model} did not answer within {GEMINI_TIMEOUT} seconds.", err
            except _NETWORK_ERRORS as err:
                problem, cause = "Could not reach Gemini. Check your connection.", err
                queue = [m for m in queue if m == model]  # another model is behind the same line
            except json.JSONDecodeError as err:
                problem, cause = f"{model} sent a broken answer.", err
            if not queue:
                names = ", ".join(dict.fromkeys(tried))
                raise BrainError(
                    f"{problem} Gave up after {len(tried)} tries ({names}). "
                    "Try again in a minute, or run `copilot check` to see what is slow."
                ) from cause
            log.warning("%s Trying %s...", problem, queue[0])

    def _explain(self, err: genai_errors.APIError, model: str) -> str:
        if err.code in (401, 403) or "api key" in (err.message or "").lower():
            return "Gemini rejected the API key. Check GEMINI_API_KEY."
        if err.code == 404:
            return f"Model '{model}' was not found. Check COPILOT_MODEL."
        if err.code in (503, 504):
            return f"{model} is overloaded on Google's side ({err.code})."
        if err.code == 429:
            return f"{model}'s rate limit was reached; free keys also have daily caps."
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
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as err:
            raise BrainError(self._explain(err)) from err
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

    def _explain(self, err: anthropic.APIError) -> str:
        if isinstance(err, anthropic.APIConnectionError):
            return "Could not reach Claude. Check your connection."
        known = {
            401: "Claude rejected the API key. Check ANTHROPIC_API_KEY.",
            404: f"Model '{self.model}' was not found. Check COPILOT_MODEL.",
            429: "Claude's rate limit was reached. Wait a minute, then retry.",
        }
        code = err.status_code
        return known.get(code, f"Claude returned an error ({code}): {err.message}")


def get_brain(settings: Settings) -> Brain:
    if settings.brain == "demo":
        from .demo import DemoBrain

        return DemoBrain()
    if settings.brain == "claude":
        return ClaudeBrain(settings.model)
    return GeminiBrain(settings.model)
