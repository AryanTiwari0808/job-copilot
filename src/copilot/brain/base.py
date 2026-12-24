"""The Brain interface."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from crewai import BaseLLM

T = TypeVar("T", bound=BaseModel)


class BrainError(Exception):
    """The LLM is not configured, or did not return a valid answer."""


class Brain(ABC):
    """A swappable LLM. Subclasses supply `llm`; answers are always validated."""

    @property
    @abstractmethod
    def llm(self) -> BaseLLM:
        """The CrewAI model object. Crews pass it to their agents."""

    def ask(self, prompt: str, schema: type[T]) -> T:
        """Ask one question and return a validated `schema`, retrying once."""
        request = (
            f"{prompt}\n\nReply with only a JSON object that matches this schema:\n"
            f"{json.dumps(schema.model_json_schema())}"
        )
        try:
            return self._ask_once(request, schema)
        except ValidationError as error:
            retry = f"{request}\n\nYour last reply was not valid:\n{error}\nFix it."
        try:
            return self._ask_once(retry, schema)
        except ValidationError as error:
            raise BrainError(f"No valid {schema.__name__} after 2 tries: {error}") from error

    def _ask_once(self, prompt: str, schema: type[T]) -> T:
        answer = self.llm.call(prompt)
        if isinstance(answer, schema):
            return answer
        text = str(answer).strip()
        # Models often wrap JSON in a Markdown code fence.
        if text.startswith("```"):
            text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
        return schema.model_validate_json(text)
