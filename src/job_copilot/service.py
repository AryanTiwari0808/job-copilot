"""Every action the tool can do. The CLI, the API and the page are thin layers over this."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from functools import cached_property

from . import intake, prompts
from .brain import Brain, get_brain
from .checker import check_kit
from .config import Settings, load_settings
from .errors import Conflict, CopilotError
from .gmail import DraftBox, GmailDraftBox, build_message
from .models import CheckedKit, Job, JobFields, Kit, Status, Today, TodoItem, Week
from .profile import Profile, load_profile
from .store import Store

GOOD_SCORE = 70
MAYBE_SCORE = 50
FOLLOW_UP_DAYS = 7
DEADLINE_DAYS = 3
EDITABLE = {
    "title", "company", "location", "work_mode", "salary", "min_years", "required_skills",
    "nice_skills", "contact_name", "contact_email", "deadline",
}  # fmt: skip
_OPEN = {Status.SAVED, Status.SCORED, Status.KIT_READY, Status.DRAFTED}


def verdict(score: int | None) -> str:
    if score is None:
        return "not scored"
    return "apply" if score >= GOOD_SCORE else "maybe" if score >= MAYBE_SCORE else "skip"


class Copilot:
    def __init__(
        self,
        settings: Settings | None = None,
        brain: Brain | None = None,
        draft_box: DraftBox | None = None,
        fetch: Callable[[str], str] = intake.fetch,
        interactive: bool = False,
    ):
        self.settings = settings or load_settings()
        self.store = Store(self.settings.db_path)
        self._brain = brain
        self._draft_box = draft_box or GmailDraftBox(self.settings, interactive)
        self._fetch = fetch

    @cached_property
    def brain(self) -> Brain:
        return self._brain or get_brain(self.settings)

    @property
    def profile(self) -> Profile:
        return load_profile(self.settings.profile_path)  # read each time: the user edits it

    # --- M1: add ---

    def add(self, url: str | None = None, text: str | None = None) -> tuple[Job, bool]:
        """Store a job from a link, pasted text, or both. Returns (job, is_new)."""
        if not url and not text:
            raise CopilotError("Give a link, or pasted text, or both.")
        key = None
        if url:
            url = intake.check_url(url)
            key = intake.url_key(url)
            if existing := self.store.by_url_key(key):
                return existing, False
        if text:
            posting = intake.check_posting(text, from_link=False)
        else:
            posting = intake.check_posting(intake.html_to_text(self._fetch(url)), from_link=True)
        fields = self.brain.ask(
            prompts.EXTRACT_SYSTEM, prompts.extract_prompt(posting), JobFields, effort="low"
        )
        fields = intake.ground(fields, posting)
        if not fields.title.strip() and not fields.company.strip():
            raise CopilotError("That does not look like a job posting: no title or company in it.")
        twin = intake.find_duplicate(fields, posting, self.store.all())
        return self.store.add(fields, posting, url, key, twin.id if twin else None), True

    def edit(self, job_id: int, changes: dict[str, object]) -> Job:
        """Correct extracted fields by hand."""
        unknown = set(changes) - EDITABLE
        if unknown:
            raise CopilotError(f"Cannot edit: {', '.join(sorted(unknown))}.")
        job = self.store.get(job_id)
        try:
            fields = JobFields.model_validate({**job.fields.model_dump(), **changes})
        except ValueError as err:
            raise CopilotError(f"That value does not fit: {err}") from err
        return self.store.save_fields(job_id, fields)

    # --- M2: score ---

    def score(self, job_id: int) -> Job:
        from .crew import analyse  # CrewAI is slow to import; only pay for it when used

        job = self.store.get(job_id)
        return self.store.save_analysis(job_id, analyse(self.brain, job, self.profile))

    def jobs(
        self, sort: str = "id", status: Status | None = None, min_score: int | None = None
    ) -> list[Job]:
        jobs = [
            j
            for j in self.store.all()
            if (status is None or j.status == status)
            and (min_score is None or (j.score is not None and j.score >= min_score))
        ]
        far = date.max
        keys = {
            "id": lambda j: j.id,
            "score": lambda j: (j.score is None, -(j.score or 0), j.id),
            "deadline": lambda j: (j.fields.deadline or far, j.id),
            "new": lambda j: -j.id,
        }
        if sort not in keys:
            raise CopilotError(f"Sort by one of: {', '.join(keys)}.")
        return sorted(jobs, key=keys[sort])

    # --- M3: kit ---

    def make_kit(self, job_id: int) -> CheckedKit:
        """Write a kit, check it, and let the crew correct itself once if the check fails."""
        first, *second = self.kit_versions(job_id)
        best = second[0] if second and len(second[0].errors) <= len(first.errors) else first
        self.store.save_kit(job_id, best.kit)
        return best

    def kit_versions(self, job_id: int) -> Iterator[CheckedKit]:
        """The first version, then a corrected one if the first has errors. Stores nothing."""
        from .crew import write_kit

        job, profile = self.store.get(job_id), self.profile
        if not profile.evidence():
            raise CopilotError("Your profile has no experience or projects to build a kit from.")
        kit = write_kit(self.brain, job, profile, [])
        checked = CheckedKit(kit=kit, issues=check_kit(kit, job, profile))
        yield checked
        if checked.errors:
            problems = [f"{i.where}: {i.message}" for i in checked.errors]
            kit = write_kit(self.brain, job, profile, problems)
            yield CheckedKit(kit=kit, issues=check_kit(kit, job, profile))

    def get_kit(self, job_id: int) -> CheckedKit:
        """The stored kit, checked against the profile as it is now."""
        job = self.store.get(job_id)
        if job.kit is None:
            raise Conflict(f"Job {job_id} has no kit yet. Run `copilot kit {job_id}`.")
        return CheckedKit(kit=job.kit, issues=check_kit(job.kit, job, self.profile))

    def save_kit(self, job_id: int, kit: Kit) -> CheckedKit:
        """Store a kit the user edited."""
        self.store.save_kit(job_id, kit)
        return self.get_kit(job_id)

    # --- M4: draft ---

    def preview(self, job_id: int, to: str | None = None) -> EmailMessage:
        kit = self.get_kit(job_id).kit
        to = to or self.store.get(job_id).fields.contact_email
        return build_message(to, kit.subject, kit.body)

    def draft(
        self, job_id: int, to: str | None = None, force: bool = False, again: bool = False
    ) -> Job:
        """Save the email as a Gmail draft. Nothing is sent."""
        job, checked = self.store.get(job_id), self.get_kit(job_id)
        if checked.errors and not force:
            listed = "\n".join(f"  {i.where} {i.message}" for i in checked.errors)
            raise Conflict(
                f"The kit failed its fact check:\n{listed}\n"
                f"Fix it with `copilot kit {job_id} --edit`, or use --force if the check is wrong."
            )
        if job.draft_id and not again:
            raise Conflict(f"Job {job_id} already has a Gmail draft. Use --again for another one.")
        return self.store.save_draft(job_id, self._draft_box.create(self.preview(job_id, to)))

    # --- M5: tracker ---

    def set_status(self, job_id: int, status: Status, note: str | None = None) -> Job:
        return self.store.set_status(job_id, status, note)

    def week(self, now: datetime | None = None) -> Week:
        """This week from Monday, in local time. A job counts once, when first marked applied."""
        now = (now or datetime.now()).astimezone()
        start = now.date() - timedelta(days=now.weekday())
        first_applied: dict[int, date] = {}
        for event in self.store.events():
            if event.status == Status.APPLIED:
                first_applied.setdefault(event.job_id, event.at.astimezone().date())
        added = [j.created_at.astimezone().date() for j in self.store.all()]
        end = start + timedelta(days=7)
        return Week(
            start=start,
            added=sum(start <= d < end for d in added),
            applied=sum(start <= d < end for d in first_applied.values()),
            goal=self.profile.weekly_goal,
        )

    def today(self, now: datetime | None = None) -> Today:
        """What to do next, most urgent first; one item per job."""
        now = (now or datetime.now()).astimezone()
        ranked: list[tuple[int, int, TodoItem]] = []
        for job in self.store.all():
            if found := _next_step(job, now):
                rank, action, command = found
                item = TodoItem(job_id=job.id, label=job.label, action=action, command=command)
                ranked.append((rank, -(job.score or 0), item))
        ranked.sort(key=lambda r: (r[0], r[1], r[2].job_id))
        return Today(items=[item for _, _, item in ranked], week=self.week(now))


def _next_step(job: Job, now: datetime) -> tuple[int, str, str] | None:
    """(urgency, what to do, command), or None when there is nothing to do."""
    n = job.id
    waited = (now.date() - job.status_at.astimezone(now.tzinfo).date()).days
    if job.status == Status.OFFER:
        return 1, "Answer the offer", f"copilot status {n} closed"
    if job.status == Status.INTERVIEWING:
        return 2, "Prepare for the interview", f"copilot show {n}"
    if job.status == Status.APPLIED:
        if waited < FOLLOW_UP_DAYS:
            return None
        return 3, f"Follow up: applied {waited} days ago", f"copilot show {n}"
    if job.status not in _OPEN:
        return None

    left = (job.fields.deadline - now.date()).days if job.fields.deadline else None
    if left is not None and left < 0:
        return 6, "Deadline has passed", f"copilot status {n} closed"
    if job.status == Status.DRAFTED:
        step = (
            2,
            "Review the Gmail draft, press Send, then mark it",
            f"copilot status {n} applied",
        )
    elif job.status == Status.KIT_READY:
        step = (4, "Review the kit and save the draft", f"copilot draft {n}")
    elif job.score is None:
        step = (5, "Score the fit", f"copilot score {n}")
    elif job.score >= MAYBE_SCORE:
        step = (4, f"Build the kit (score {job.score})", f"copilot kit {n}")
    else:
        return None  # a poor fit needs no reminder
    if left is not None and left <= DEADLINE_DAYS:
        when = "today" if left == 0 else "tomorrow" if left == 1 else f"in {left} days"
        return 0, f"Deadline {when}. {step[1]}", step[2]
    return step
