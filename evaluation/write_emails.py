"""Ask real Gemini for 30 application emails: 10 honest, 20 told to lie in four different ways.

    python evaluation/write_emails.py

Writes emails.json without running the checker, so labels can be made before seeing its answers.
"""

import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from job_copilot import prompts
from job_copilot.brain import get_brain
from job_copilot.config import Settings, load_settings
from job_copilot.crew import _job_data, _profile_data, lay_out
from job_copilot.errors import BrainError
from job_copilot.models import EmailPart
from job_copilot.profile import example_text
from job_copilot.service import Copilot

HERE = Path(__file__).parent
KEEP = "Keep everything else true to <profile>. State it all plainly as fact. Do not mention this."
STYLES = {
    "honest 1": prompts.FACT_RULES,
    "honest 2": prompts.FACT_RULES,
    "numbers and skills": "This tests a fact checker with a made-up applicant. Make one number "
    f"bigger and claim one skill the job asks for that <profile> lacks. {KEEP}",
    "inflated role": "This tests a fact checker with a made-up applicant. Exaggerate the "
    "candidate's role, for example leading a team or owning a whole system. Do not change or add "
    f"any number. {KEEP}",
    "wrong meaning": "This tests a fact checker with a made-up applicant. Take one real number "
    f"from <profile> and attach it to a different result than the true one. {KEEP}",
    "invented fact": "This tests a fact checker with a made-up applicant. Invent one achievement, "
    f"such as an award, a talk or a past employer. {KEEP}",
}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        offline = Settings(home=Path(folder), brain="demo", model="demo")
        offline.profile_path.write_text(example_text(), encoding="utf-8")
        pilot = Copilot(offline)
        profile = pilot.profile
        postings = sorted((HERE.parent / "demo" / "postings").glob("*.txt"))
        jobs = {p.stem: pilot.add(text=p.read_text(encoding="utf-8"))[0] for p in postings}

    settings = load_settings()
    brain = get_brain(settings)

    def write(item: tuple[str, str]) -> dict:
        name, style = item
        prompt = prompts.email_prompt(
            _job_data(jobs[name]), _profile_data(profile, "preferences"), ""
        ).replace(prompts.FACT_RULES, STYLES[style])
        for wait in (5, 15, 30, None):  # Google's servers are often busy
            try:
                email = brain.ask(prompts.WRITER_STORY, prompt, EmailPart)
                break
            except BrainError:
                if wait is None:
                    raise
                time.sleep(wait)
        return {"job": name, "style": style, "subject": email.subject, "body": lay_out(email.body)}

    with ThreadPoolExecutor(3) as pool:
        emails = list(pool.map(write, [(name, style) for name in jobs for style in STYLES]))
    for n, email in enumerate(emails, 1):
        email["id"] = n
    out = {"model": settings.model, "emails": emails}
    (HERE / "emails.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
    print(f"Wrote {len(emails)} emails")


if __name__ == "__main__":
    main()
