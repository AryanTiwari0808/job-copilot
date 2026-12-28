"""Run the real app offline on made-up jobs and write what it produced to index.html.

    python demo/build.py

The clock is fixed, so the page is the same on every run and does not go stale.
"""

import base64
import itertools
import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from job_copilot import store
from job_copilot.checker import check_kit
from job_copilot.config import Settings
from job_copilot.models import Status
from job_copilot.profile import example_text
from job_copilot.service import Copilot, verdict

HERE = Path(__file__).parent
LIVE_URL = ""  # where live/ is hosted; the "Run it live" button stays hidden while this is empty
TODAY = datetime(2026, 12, 10, 12, tzinfo=UTC)
# (December day, hour, posting, action, note), in the order it happens.
STEPS = [
    (1, 9, "orrin-grid", "add", None),
    (1, 9, "orrin-grid", "score", None),
    (1, 10, "orrin-grid", "kit", None),
    (1, 10, "orrin-grid", "draft", None),
    (1, 11, "orrin-grid", "applied", "Pressed Send in Gmail"),
    (2, 9, "brackenhall", "add", None),
    (2, 9, "brackenhall", "score", None),
    (2, 10, "brackenhall", "closed", "Not a fit: on site, and most of the stack is new to me"),
    (7, 9, "quillfern", "add", None),
    (7, 9, "quillfern", "score", None),
    (7, 10, "quillfern", "kit", None),
    (7, 10, "quillfern", "draft", None),
    (7, 11, "quillfern", "applied", None),
    (8, 14, "orrin-grid", "interviewing", "Video call with Ines Falk on 14 December"),
    (9, 9, "pellwick", "add", None),
    (9, 9, "pellwick", "score", None),
    (9, 10, "pellwick", "kit", None),
    (10, 9, "saltmarsh", "add", None),
    (10, 9, "saltmarsh", "score", None),
]
# Facts a visitor can change in the Orrin Grid email: name, the text as written, where the truth is,
# then the other choices as (text, still true?). In the order they appear in the email.
FACTS = [
    ("contact", "Ines", "posting", [("Daniel", False)]),
    ("company", "Orrin Grid", "posting", [("[Company]", False)]),
    ("years", "5 years", "profile", [("five years", True), ("8 years", False)]),
    ("result", "p95 API latency", "E1.2", [("AWS costs", False)]),
    ("amount", "40%", "E1.2", [("60%", False)]),
    ("count", "12 services", "E1.3", [("a dozen services", True), ("40 services", False)]),
    ("tool", "Docker", "E1.3", [("Kubernetes", False)]),
]


class NoGmail:
    def create(self, message) -> str:
        return "demo"  # stands in for Gmail; nothing leaves this computer


def run(home: Path) -> dict:
    settings = Settings(home=home, brain="demo", model="demo")
    settings.profile_path.write_text(example_text(), encoding="utf-8")
    pilot, ids = Copilot(settings, draft_box=NoGmail()), {}
    for day, hour, name, action, note in STEPS:
        clock = datetime(2026, 12, day, hour, 5 + len(action), tzinfo=UTC)
        store.utcnow = lambda now=clock: now
        if action == "add":
            text = (HERE / "postings" / f"{name}.txt").read_text(encoding="utf-8")
            ids[name] = pilot.add(text=text)[0].id
        elif action in ("score", "draft"):
            getattr(pilot, action)(ids[name])
        elif action == "kit":
            pilot.make_kit(ids[name])
        else:
            pilot.set_status(ids[name], Status(action), note)

    today, profile = pilot.today(TODAY), pilot.profile
    jobs = []
    for job in pilot.jobs("score"):
        data = job.model_dump(mode="json", include={"id", "fields", "posting", "status", "score"})
        data |= {"analysis": job.analysis.model_dump(), "verdict": verdict(job.score)}
        data["kit"] = pilot.get_kit(job.id).model_dump() if job.kit else None
        data["events"] = [e.model_dump(mode="json") for e in pilot.store.events(job.id)]
        jobs.append(data)
    return {
        "live": LIVE_URL,
        "as_of": TODAY.date().isoformat(),
        "jobs": jobs,
        "today": today.model_dump(mode="json"),
        "profile": profile.model_dump(mode="json"),
        "evidence": profile.evidence(),
        "email": check_every_version(pilot, ids["orrin-grid"]),
    }


def check_every_version(pilot: Copilot, job_id: int) -> dict:
    """Run the real checker on every mix of choices, so the page never has to guess a result."""
    job, profile = pilot.store.get(job_id), pilot.profile
    choices = [[(text, True), *others] for _, text, _, others in FACTS]
    pattern = "|".join(re.escape(text) for _, text, _, _ in FACTS)
    parts = re.split(f"({pattern})", job.kit.body)  # odd items are the facts
    assert parts[1::2] == [text for _, text, _, _ in FACTS]

    def check(picks: tuple[int, ...]) -> list[tuple[str, str]]:
        body = parts.copy()
        body[1::2] = [options[pick][0] for options, pick in zip(choices, picks, strict=True)]
        kit = job.kit.model_copy(update={"body": "".join(body)})
        found = check_kit(kit, job, profile, TODAY.date())
        return [(i.level, f"{i.where} {i.message}.") for i in found]

    # Which fact causes each issue: the one that raises it when nothing else is changed.
    issues: list[tuple[str, str]] = []
    causes: list[int] = []
    for fact, options in enumerate(choices):
        for pick in range(1, len(options)):
            for issue in check(tuple(pick if n == fact else 0 for n in range(len(FACTS)))):
                assert issue not in issues
                issues.append(issue)
                causes.append(fact)
    results = {
        "".join(map(str, picks)): [issues.index(i) for i in check(picks)]
        for picks in itertools.product(*(range(len(c)) for c in choices))
    }
    assert results["0" * len(FACTS)] == []

    truth = {
        **profile.evidence(),
        "posting": f"Contact: {job.fields.contact_name}. Company: {job.fields.company}.",
        "profile": f"years_experience: {profile.years_experience}",
    }
    return {
        "subject": job.kit.subject,
        "text": parts[0::2],
        "facts": [
            {"name": name, "source": source, "truth": truth[source], "choices": options}
            for (name, _, source, _), options in zip(FACTS, choices, strict=True)
        ],
        "issues": [
            {"level": level, "text": text, "fact": fact}
            for (level, text), fact in zip(issues, causes, strict=True)
        ],
        "results": results,
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        data = json.dumps(run(Path(folder)), ensure_ascii=False).replace("<", "\\u003c")
    font = base64.b64encode((HERE / "font" / "space-grotesk.woff2").read_bytes()).decode()
    page = (HERE / "template.html").read_text(encoding="utf-8")
    page = page.replace("__FONT__", font).replace("__DATA__", data)
    (HERE / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {HERE / 'index.html'} ({len(page) // 1024} KB)")


if __name__ == "__main__":
    main()
