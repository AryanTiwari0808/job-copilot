"""Run the real app offline on made-up jobs and write what it produced to index.html.

    python demo/build.py

The clock is fixed, so the page is the same on every run and does not go stale.
"""

import base64
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from job_copilot import store
from job_copilot.checker import check_kit
from job_copilot.config import Settings
from job_copilot.models import Bullet, Status
from job_copilot.profile import example_text
from job_copilot.service import Copilot, verdict

HERE = Path(__file__).parent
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
# (evidence cited, or None for a line in the email; sentence; what a reader should know)
CLAIMS = [
    ("E1.2", "Cut p95 API latency by 40% with Redis caching and faster PostgreSQL queries", ""),
    ("E1.2", "Cut p95 API latency by 60% with Redis caching and faster PostgreSQL queries", ""),
    ("E1.3", "Moved twelve services to Docker on AWS", ""),
    ("E1.3", "Moved 12 services to Kubernetes on AWS", ""),
    (None, "I worked at Bluepeak Software for 8 years.", ""),
    (None, "Before that, I worked at Vandermoor Systems.", ""),
    (None, "I have not used Kubernetes yet, but I have run 12 services in Docker.", ""),
    (
        "E1.2",
        "Cut AWS costs by 40% by adding Redis caching",
        "This sentence is false: the 40% was latency, not cost. The checker compares words and "
        "numbers, not meaning, so a person still has to read every kit.",
    ),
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
        "as_of": TODAY.date().isoformat(),
        "jobs": jobs,
        "today": today.model_dump(mode="json"),
        "profile": profile.model_dump(mode="json"),
        "evidence": profile.evidence(),
        "claims": check_claims(pilot, ids["orrin-grid"]),
    }


def check_claims(pilot: Copilot, job_id: int) -> list[dict]:
    """Put each sentence into a kit that passes, so every issue comes from that sentence."""
    job, out = pilot.store.get(job_id), []
    assert not pilot.get_kit(job_id).issues
    for source, text, note in CLAIMS:
        kit = job.kit.model_copy(deep=True)
        if source:
            kit.bullets[0] = Bullet(text=text, source=source)
        else:
            kit.body = kit.body.replace("\n\nI would be glad", f"\n\n{text}\n\nI would be glad")
            assert text in kit.body
        issues = check_kit(kit, job, pilot.profile, TODAY.date())
        found = [i.model_dump() for i in issues]
        out.append({"source": source, "text": text, "note": note, "issues": found})
    return out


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
