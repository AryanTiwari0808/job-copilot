"""The offline demo brain: fixed rules instead of a language model.

It exists so the tests and `copilot demo` run without a key, a network or a bill. It goes through
the same crews and checker as Claude, but it only matches keywords and fills templates.
"""

from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel

from .errors import BrainError
from .models import Analysis, Bullet, EmailPart, JobFields, ResumePart
from .prompts import read_tag
from .skills import find_skills, same_skill


class DemoBrain:
    name = "demo"

    def ask(self, system: str, prompt: str, schema: type[BaseModel], effort: str = "medium"):
        if schema is JobFields:
            return _extract(read_tag("posting", prompt))
        job, profile = read_tag("job", prompt), read_tag("profile", prompt)
        if schema is Analysis:
            return _analyse(job, profile)
        if schema is ResumePart:
            return _resume(job, profile, read_tag("evidence", prompt))
        if schema is EmailPart:
            return _email(job, profile)
        raise BrainError(f"The demo brain cannot fill {schema.__name__}.")


def _label(text: str, *names: str) -> str | None:
    match = re.search(rf"^(?:{'|'.join(names)})\s*:\s*(.+)$", text, re.I | re.M)
    return match[1].strip() if match else None


def _extract(posting: str) -> JobFields:
    first = posting.splitlines()[0].strip()
    title, company = _label(posting, "title", "job title", "role", "position"), None
    if not title:
        title, _, company = first.partition(" at ")
        if not company:
            title, _, company = first.partition(" - ")
    company = _label(posting, "company", "employer") or company or ""

    nice = re.search(r"^.*(nice to have|bonus|preferred|a plus)\b", posting, re.I | re.M)
    must_text = posting[: nice.start()] if nice else posting
    required = find_skills(must_text)
    optional = [s for s in find_skills(posting[nice.start() :] if nice else "")]

    years = re.search(r"(\d{1,2})\s*\+?\s*(?:-\s*\d+\s*)?years", posting, re.I)
    email = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", posting)
    contact = _label(posting, "contact", "recruiter", "hiring manager")
    contact_name = re.match(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+){1,2}", contact or "")
    mode = re.search(r"\b(remote|hybrid|on-?site)\b", posting, re.I)
    return JobFields(
        title=title.strip(),
        company=company.strip(),
        location=_label(posting, "location"),
        work_mode=mode[1].lower().replace("-", "") if mode else None,
        salary=_label(posting, "salary", "pay", "compensation"),
        min_years=int(years[1]) if years else None,
        required_skills=required,
        nice_skills=[s for s in optional if s not in required],
        contact_name=contact_name[0] if contact_name else None,
        contact_email=email[0] if email else None,
        deadline=_deadline(_label(posting, "deadline", "apply by") or ""),
        summary=f"{title.strip()} role. (Demo summary)",
    )


def _deadline(text: str) -> date | None:
    match = re.search(r"\d{4}-\d{2}-\d{2}", text)
    try:
        return date.fromisoformat(match[0]) if match else None
    except ValueError:
        return None


def _known(profile: dict) -> list[str]:
    texts = [h for role in profile.get("experience", []) for h in role["highlights"]]
    texts += [p["description"] for p in profile.get("projects", [])]
    return profile["skills"] + find_skills("\n".join(texts))


def _split(wanted: list[str], known: list[str]) -> tuple[list[str], list[str]]:
    have = [w for w in wanted if any(same_skill(w, k) for k in known)]
    return have, [w for w in wanted if w not in have]


def _analyse(job: dict, profile: dict) -> Analysis:
    known = _known(profile)
    have, missing = _split(job["required_skills"], known)
    skills = round(100 * len(have) / len(job["required_skills"])) if job["required_skills"] else 50
    wanted, years = job.get("min_years"), profile["years_experience"]
    experience = 75 if wanted is None else min(100, round(100 * years / max(wanted, 1)))
    prefs = profile.get("preferences", {})
    modes, places = prefs.get("work_modes", []), prefs.get("locations", [])
    mode, place = job.get("work_mode"), (job.get("location") or "").lower()
    points = [
        60 if not (mode and modes) else (100 if mode in modes else 20),
        60 if not (place and places) else (100 if any(p.lower() in place for p in places) else 30),
    ]
    if mode == "remote" and "remote" in modes:
        points[1] = 100
    gaps = [f"{s} is required and not in your profile" for s in missing[:3]]
    if wanted and years < wanted:
        gaps.append(f"Asks for {wanted}+ years; you have {years}")
    return Analysis(
        skills=skills,
        experience=experience,
        preferences=round(sum(points) / len(points)),
        strengths=[f"{s} is in your profile" for s in have[:4]],
        gaps=gaps,
        reason=f"You show {len(have)} of {len(job['required_skills'])} required skills. (Demo)",
    )


def _ranked(job: dict, evidence: dict[str, str]) -> list[tuple[str, str]]:
    wanted = job["required_skills"] + job["nice_skills"]
    return sorted(
        evidence.items(),
        key=lambda item: -sum(any(same_skill(w, s) for s in find_skills(item[1])) for w in wanted),
    )


def _resume(job: dict, profile: dict, evidence: dict[str, str]) -> ResumePart:
    have, _ = _split(job["required_skills"], profile["skills"])
    return ResumePart(
        summary=f"{profile['headline']}. {profile['years_experience']} years of experience"
        + (f", including {', '.join(have[:4])}." if have else "."),
        bullets=[
            Bullet(text=re.sub(r" \([^()]*\)$", "", text), source=key)
            for key, text in _ranked(job, evidence)[:4]
        ],
    )


def _email(job: dict, profile: dict) -> EmailPart:
    highlights = {
        f"{i}.{j}": h
        for i, role in enumerate(profile.get("experience", []))
        for j, h in enumerate(role["highlights"])
    }
    proof = [text for _, text in _ranked(job, highlights)[:2]]
    title, company = job["title"] or "open role", job["company"] or "your company"
    greeting = f"Hi {job['contact_name'].split()[0]}," if job.get("contact_name") else "Hello,"
    lines = [
        greeting,
        f"I would like to apply for the {title} position at {company}.",
        f"I have {profile['years_experience']} years of experience. "
        + ("Two results that match what you describe:" if len(proof) == 2 else "")
        + "".join(f"\n- {p}" for p in proof),
        "I would be glad to talk about how I could help your team.",
        f"Best regards,\n{profile['name']}",
    ]
    return EmailPart(subject=f"{title} application: {profile['name']}", body="\n\n".join(lines))
