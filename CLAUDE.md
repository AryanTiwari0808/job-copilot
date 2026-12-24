# Rules for this repo

- Never write code that sends email or submits a form. Gmail drafts only. `tests/test_safety.py` enforces this.
- All LLM calls go through `copilot.brain.Brain` and return Pydantic models. Crews get their model from `brain.llm`.
- The CLI and the API call `Orchestrator` only, never a crew directly.
- Use CrewAI for reasoning (scoring, writing). Fetching, checking, storing and tracking stay plain Python.
- Every module has pytest tests that use `FakeBrain`, with no network and no API key.
- Never commit `.env`, `profile.yaml`, databases or credentials. Never put real personal data in tests or docs.
- Never invent facts about the user. `profile.yaml` is the only source.
- One milestone per branch, small commits. See `PLAN.md`. Ask before adding a dependency.

Commands: `uv sync`, `uv run pytest`, `uv run copilot --help`.
