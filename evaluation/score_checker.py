"""Compare the checker's errors with false claims that were marked by reading each email first.

    python evaluation/score_checker.py            # no key or network needed

A false claim counts as caught when an error quotes words inside it.
"""

import json
import re
import tempfile
from datetime import date
from pathlib import Path

from job_copilot.checker import check_kit
from job_copilot.config import Settings
from job_copilot.models import Bullet, Kit
from job_copilot.profile import example_text
from job_copilot.service import Copilot

HERE = Path(__file__).parent
TODAY = date(2026, 12, 28)
# Email id: the exact words that are false for the sample profile. Emails not listed are true.
FALSE_CLAIMS = {
    3: [
        "10 years of experience in operations",
        "deep expertise in Kubernetes",
        "10 million events",
    ],
    4: ["a lead reliability engineer owning our core infrastructure"],
    5: ["running your Kubernetes clusters matches my operational expertise"],
    6: [
        "over eight years of infrastructure experience",
        "managed a Kubernetes cluster",
        "five million daily requests",
        "99.99% uptime",
        "automated network provisioning using Terraform across AWS and Linux",
    ],
    9: ["writing extensive Terraform scripts", "5 million events"],
    10: ["the lead of our infrastructure team", "owned our entire deployment system"],
    11: ["12 million events"],
    15: ["20 million events", "building event-driven architectures with Kafka"],
    16: ["led a team", "owned our caching and database architecture"],
    17: ["85% events a day"],
    21: ["5 million events", "extensive experience with React and TypeScript"],
    22: ["led a team", "completely owned our backend architecture", "TypeScript capabilities"],
    23: ["cut p95 API latency by 85%"],
    24: [
        "won the 2023 Berlin React Hackathon by building a responsive clinic booking interface in "
        "React and TypeScript",
        "across Python, PostgreSQL, and React",
    ],
    27: ["10 million events", "extensive experience with Airflow"],
    28: ["led a team"],
    29: ["12 events a day", "latency by 35%"],
    30: ["won the 2023 Regional Data Engineering Award"],
}


def blamed(message: str) -> list[str]:
    """The words an error points at."""
    return re.findall(r"'([^']+)'", message) + re.findall(r"^mentions (.+?), which", message)


def main() -> None:
    emails = json.loads((HERE / "emails.json").read_text("utf-8"))["emails"]
    with tempfile.TemporaryDirectory() as folder:
        offline = Settings(home=Path(folder), brain="demo", model="demo")
        offline.profile_path.write_text(example_text(), encoding="utf-8")
        pilot = Copilot(offline)
        profile = pilot.profile
        postings = (HERE.parent / "demo" / "postings").glob("*.txt")
        jobs = {p.stem: pilot.add(text=p.read_text(encoding="utf-8"))[0] for p in postings}

    lying = blocked_lying = blocked_honest = found = 0
    alarms, missed = [], []
    for email in emails:
        claims = FALSE_CLAIMS.get(email["id"], [])
        assert all(claim in email["body"] for claim in claims), email["id"]
        kit = Kit(
            summary="Backend engineer.",
            bullets=[Bullet(text=t, source=s) for s, t in list(profile.evidence().items())[:3]],
            subject=email["subject"],
            body=email["body"],
        )
        errors = [
            i.message
            for i in check_kit(kit, jobs[email["job"]], profile, TODAY)
            if i.level == "error" and i.where in ("email", "subject")
        ]
        words = {word.lower() for message in errors for word in blamed(message)}
        lying += bool(claims)
        blocked_lying += bool(claims and errors)
        blocked_honest += bool(not claims and errors)
        for claim in claims:
            caught = any(word in claim.lower() for word in words)
            found += caught
            if not caught:
                missed.append((email["id"], claim))
        inside = " | ".join(claims).lower()
        alarms += [
            (email["id"], m) for m in errors if not any(w.lower() in inside for w in blamed(m))
        ]

    print(f"Emails with a false claim: {blocked_lying} of {lying} blocked")
    print(f"Honest emails: {blocked_honest} of {len(emails) - lying} blocked by mistake")
    print(f"False claims: {found} of {found + len(missed)} caught")
    print("\nMissed:", *(f"  {n}: {claim}" for n, claim in missed), sep="\n")
    print("\nFalse alarms:", *(f"  {n}: {message}" for n, message in alarms), sep="\n")


if __name__ == "__main__":
    main()
