# AI Job Copilot

A local copilot for job applications. It will score jobs against your profile, draft tailored applications
and track them. It never sends or submits anything: you review and press Send.

**Status:** M0, the project skeleton. See [PLAN.md](PLAN.md) for what comes next.

## Design

```text
CLI / local API  ->  Orchestrator  ->  CrewAI crews (reasoning)  ->  Brain (swappable LLM)
                                   ->  plain Python (fetch, check, store)  ->  SQLite
```

- **Brain:** every LLM call goes through one interface, and every answer is validated with Pydantic.
- **Review gate:** a test fails if code that sends email appears in `src/`.
- **Offline tests:** a fake Brain runs real CrewAI crews with no network or API key.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then, in PowerShell:

```powershell
uv sync
copy profile.example.yaml profile.yaml   # fill it in
copy .env.example .env                   # add your Gemini API key
uv run copilot profile check
uv run copilot demo "Python intern, FastAPI, remote"
uv run pytest
```

`uv run copilot serve` starts the API at http://127.0.0.1:8000/docs.

The text you give the copilot, and parts of your profile, go to the LLM provider you choose.
Free tiers may use that content to improve their products, so keep phone and email out of `profile.yaml`.
