"""A Brain with scripted answers, for tests and offline demos."""

from functools import cached_property
from typing import Any

from crewai import BaseLLM

from copilot.brain.base import Brain


class FakeLLM(BaseLLM):
    answers: list[str]
    prompts: list[Any] = []

    def call(self, messages, *args, response_model=None, **kwargs):
        self.prompts.append(messages)
        if not self.answers:
            raise AssertionError("FakeBrain has no answers left")
        answer = self.answers.pop(0)
        return response_model.model_validate_json(answer) if response_model else answer


class FakeBrain(Brain):
    def __init__(self, *answers: str):
        self._answers = list(answers)

    @cached_property
    def llm(self) -> FakeLLM:
        return FakeLLM(model="fake", answers=self._answers)

    @property
    def prompts(self) -> list[Any]:
        """Everything the app sent to the LLM."""
        return self.llm.prompts
