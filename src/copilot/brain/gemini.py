"""The default Brain. Any provider CrewAI supports works by changing COPILOT_MODEL."""

import os
from functools import cached_property

from crewai import LLM, BaseLLM

from copilot.brain.base import Brain, BrainError

DEFAULT_MODEL = "gemini/gemini-3.8-flash"


class GeminiBrain(Brain):
    def __init__(self, model: str | None = None):
        self.model = model or os.getenv("COPILOT_MODEL") or DEFAULT_MODEL

    @cached_property
    def llm(self) -> BaseLLM:
        has_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if self.model.startswith("gemini/") and not has_key:
            raise BrainError("GEMINI_API_KEY is not set. Copy .env.example to .env and add it.")
        try:
            return LLM(model=self.model)
        except ImportError as error:  # CrewAI's answer to a model name it can't place
            raise BrainError(f"CrewAI can't use COPILOT_MODEL={self.model}: {error}") from error
