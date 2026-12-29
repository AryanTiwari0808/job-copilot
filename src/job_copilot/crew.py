"""The CrewAI crews: a job analyst for the score; a strategist and a writer for the kit."""

from __future__ import annotations

import os
import re
from typing import Any

# Set before CrewAI is imported. Prompts here hold someone's resume, so nothing is reported.
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["CREWAI_DISABLE_TRACKING"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
os.environ["CREWAI_DISABLE_VERSION_CHECK"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"

from crewai import Agent, Crew, Process, Task  # noqa: E402
from crewai.llms.base_llm import BaseLLM  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from . import prompts  # noqa: E402
from .brain import Brain, Effort  # noqa: E402
from .errors import BrainError  # noqa: E402
from .models import Analysis, EmailPart, Job, Kit, ResumePart  # noqa: E402
from .profile import Profile  # noqa: E402


class BrainLLM(BaseLLM):
    """Lets CrewAI agents think with our Brain.

    One place then handles every provider's quirks: for example, CrewAI's own Anthropic adapter is
    pinned to an SDK from 2025 and forces `tool_choice` for structured output, which current Claude
    models reject. This also lets the offline demo brain run through the very same crews.
    """

    brain: Any = None
    effort: str = "medium"

    def call(
        self,
        messages: Any,
        tools: Any = None,
        callbacks: Any = None,
        available_functions: Any = None,
        from_task: Any = None,
        from_agent: Any = None,
        response_model: type[BaseModel] | None = None,
    ) -> str:
        if response_model is None:
            raise BrainError("Every crew task must declare its output model.")
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        prompt = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
        return self.brain.ask(system, prompt, response_model, self.effort).model_dump_json()

    def get_input_tokens_count(
        self, messages: Any, tools: Any = None, response_model: Any = None
    ) -> int:
        """A rough size is enough: postings are capped far below the context window."""
        return len(str(messages)) // 4

    def supports_function_calling(self) -> bool:
        return True  # makes CrewAI pass response_model instead of parsing prose

    def supports_stop_words(self) -> bool:
        return False


class _KeepNothing:
    """Replaces CrewAI's log of task outputs.

    CrewAI saves every output to a database in the user's data folder, for its replay command.
    Ours hold resume text, which belongs only in the user's own copilot.db.
    """

    def reset(self) -> None: ...

    def update(self, task_index: int, log: dict) -> None: ...

    def load(self) -> list:
        return []


def _agent(brain: Brain, role: str, goal: str, story: str, effort: Effort = "medium") -> Agent:
    return Agent(
        role=role,
        goal=goal,
        backstory=story,
        llm=BrainLLM(
            model=brain.name,
            provider="custom",
            brain=brain,
            effort=effort,
            context_window_size=200_000,
        ),
        allow_delegation=False,
        max_retry_limit=0,  # the Brain already retries what is worth retrying
        verbose=False,
    )


def _run(agents: list[Agent], tasks: list[Task]) -> list[BaseModel]:
    # No `inputs` here: CrewAI would then treat {braces} in a posting as template variables.
    crew = Crew(agents=agents, tasks=tasks, process=Process.sequential, verbose=False)
    crew._task_output_handler = _KeepNothing()
    result = crew.kickoff()
    outputs = [task.pydantic for task in result.tasks_output]
    if any(output is None for output in outputs):
        raise BrainError("The crew returned an incomplete answer. Try again.")
    return outputs


def _job_data(job: Job) -> dict:
    return {**job.fields.model_dump(mode="json", exclude_none=True), "posting_text": job.posting}


def _profile_data(profile: Profile, *also_hide: str) -> dict:
    # The model has no use for contact details, so they stay on this computer.
    hidden = {"email", "phone", "weekly_goal", *also_hide}
    return profile.model_dump(mode="json", exclude_none=True, exclude=hidden)


def analyse(brain: Brain, job: Job, profile: Profile) -> Analysis:
    analyst = _agent(
        brain, prompts.ANALYST_ROLE, prompts.ANALYST_GOAL, prompts.ANALYST_STORY, effort="low"
    )
    task = Task(
        description=prompts.score_prompt(_job_data(job), _profile_data(profile)),
        expected_output="Three scores, strengths, gaps, and a short reason.",
        agent=analyst,
        output_pydantic=Analysis,
    )
    return _run([analyst], [task])[0]


def lay_out(body: str) -> str:
    """Give an email that came back as one block its greeting and sign-off lines."""
    body = body.strip()
    if "\n" in body:
        return body
    body = re.sub(r"^((?:Dear|Hi|Hello)\b[^,.!?]{0,60},)\s+", r"\1\n\n", body)
    closing = r"((?:Best|Kind|Warm) regards|Regards|Sincerely|Yours sincerely|Many thanks),"
    return re.sub(rf"(?<=[.!?])\s+{closing}\s+(?=[^.]{{1,60}}$)", r"\n\n\1,\n", body)


def write_kit(brain: Brain, job: Job, profile: Profile, problems: list[str]) -> Kit:
    # Preferences include a minimum salary, which must not end up in an email.
    job_data, profile_data = _job_data(job), _profile_data(profile, "preferences")
    feedback = prompts.feedback_block(problems)
    strategist = _agent(
        brain, prompts.STRATEGIST_ROLE, prompts.STRATEGIST_GOAL, prompts.STRATEGIST_STORY
    )
    writer = _agent(brain, prompts.WRITER_ROLE, prompts.WRITER_GOAL, prompts.WRITER_STORY)
    resume_task = Task(
        description=prompts.resume_prompt(job_data, profile_data, profile.evidence(), feedback),
        expected_output="A resume summary and 3 to 6 bullets with evidence ids.",
        agent=strategist,
        output_pydantic=ResumePart,
    )
    email_task = Task(
        description=prompts.email_prompt(job_data, profile_data, feedback),
        expected_output="A subject line and a plain-text email that agree with the resume part.",
        agent=writer,
        context=[resume_task],
        output_pydantic=EmailPart,
    )
    resume, email = _run([strategist, writer], [resume_task, email_task])
    return Kit(
        summary=resume.summary,
        bullets=resume.bullets,
        subject=email.subject,
        body=lay_out(email.body),
    )
