"""The fact checker: plain Python that compares a kit with the profile and the posting.

Errors block the Gmail draft. Warnings are things a person should look at. It reads words and
numbers, not meaning, so it narrows what the user must check; it does not replace reading the kit.
"""

from __future__ import annotations

import re
from datetime import date

from .models import Issue, Job, Kit
from .profile import Profile
from .skills import GROUPS, find_skills, mentions, same_skill

_PLACEHOLDERS = [
    r"\[(?!\d+\])[^\[\]\n]{1,60}\]",
    r"\{\{?[^{}\n]{1,60}\}?\}",
    r"<(?!https?:)[A-Za-z][^<>\n@]{0,40}>",
    r"\b(?:TBD|TBC|TODO|FIXME|XX+|N/A)\b",
    r"(?i:\blorem ipsum\b)",
    r"(?i:\b(?:your|candidate|company|hiring manager'?s?|recruiter'?s?) name\b)",
    r"(?i:\binsert (?:\w+ ){0,3}here\b)",
    r"_{3,}",
]
_FIRST_PERSON = re.compile(r"\b(?:I|I['’](?:m|ve|d|ll)|[Mm]y|[Mm]e|[Ww]e|[Oo]ur)\b")
_SECOND_PERSON = re.compile(r"\b(?:you|your|you['’]re)\b", re.I)
_CLAUSE = re.compile(r"[,;:]\s+|\s+(?:and|but|while|because|since|so|which)\s+")
# "I have not used Kubernetes yet" is honest. A bare "not" is no excuse: "not only Kubernetes".
_HEDGE = re.compile(
    r"\b(?:haven['’]t|have not|don['’]t have|do not have|have no|not yet|yet to|never used"
    r"|learning|new to|eager to learn|keen to learn|want to learn|would like to learn)\b",
    re.I,
)
_WORDS = {
    word: value
    for value, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
        "sixteen seventeen eighteen nineteen twenty".split(),
        2,
    )
} | {"thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "dozen": 12}
_SCALE = {
    "k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6,
    "b": 1e9, "bn": 1e9, "billion": 1e9,
}  # fmt: skip
_NUMBER = re.compile(
    r"(?<![\w.,])(?P<cur>[$€£₹])?(?P<num>\d+(?:,\d{2,3})*(?:\.\d+)?)"
    r"(?:\s?(?P<scale>thousand|million|billion|mn|bn|[kKmMbB])\b)?"
    r"(?:\s?(?P<pct>%|percent\b|per cent\b))?"
)
_YEARS = re.compile(r"\b(\d+(?:\.\d+)?|[a-z]+)\s*\+?[\s-]+(?:years?|yrs?)\b", re.I)
_TALK = re.compile(r"\b(?:talk|call|chat|speak|meet|conversation)\b", re.I)
_MINUTES = re.compile(r"\b\d+(?:\s?(?:-|–|to)\s?\d+)?[\s-]?min(?:ute)?s?\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
_PHONE = re.compile(r"(?<![\w/.-])\+?\(?\d[\d\s().-]{7,}\d(?!\w)")
_NAME = r"[A-Z][\w&'’-]*(?:[ ](?:[A-Z][\w&'’-]*|of|and|&))*"
_EMPLOYER = re.compile(rf"\b(?:at|joined|with|for|from)\s+(?P<name>{_NAME})")
_WORKED = re.compile(r"\b(?:worked|work|working|time|role|roles|joined|engineer|developer|years)\b")
_GREETING = re.compile(
    rf"\A\s*(?:Dear|Hi|Hello|Hey)\s+(?:(?:Mr|Mrs|Ms|Mx|Dr|Prof)\b\.?\s*)?(?P<name>{_NAME})"
)
_GENERIC_GREETING = re.compile(
    r"\b(?:hiring|recruiting|recruitment|talent|people|team|manager|committee|there|all|everyone"
    r"|sir|madam|hr)\b",
    re.I,
)
_ORDINARY = {
    "i", "i'm", "i've", "i'd", "i'll", "monday", "tuesday", "wednesday", "thursday", "friday",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december", "english", "api", "apis", "resume", "cv", "re",
    "bachelor", "bachelors", "master", "masters", "internship", "honors", "honours",
}  # fmt: skip

Number = tuple[float, str]


def check_kit(kit: Kit, job: Job, profile: Profile, today: date | None = None) -> list[Issue]:
    return _Check(kit, job, profile, today or date.today()).run()


class _Check:
    def __init__(self, kit: Kit, job: Job, profile: Profile, today: date):
        self.kit, self.job, self.profile = kit, job, profile
        self.issues: list[Issue] = []
        # years_experience is compared separately, so an "8" there cannot excuse "8 services".
        self.evidence = profile.evidence()
        self.profile_text = "\n".join(
            [
                profile.headline,
                *profile.skills,
                *self.evidence.values(),
                *profile.education,
                *(f"{r.title} {r.company} {r.start} {r.end or ''}" for r in profile.experience),
                *(p.url or "" for p in profile.projects),
                *profile.links,
            ]
        )
        self.own_text = f"{self.profile_text}\n{profile.name}\n{profile.email}\n{profile.phone}"
        f = job.fields
        self.job_text = "\n".join(
            [job.posting, f.title, f.company, f.location or "", f.salary or "", f.summary]
        )
        self.profile_numbers = _numbers(self.profile_text)
        self.years = {float(profile.years_experience)} | _years(self.profile_text)
        for role in profile.experience:
            self.years |= {float(y) for y in role.tenure_years(today)}
        self.skills = profile.skills + find_skills(self.profile_text)

    def run(self) -> list[Issue]:
        self._structure()
        self._resume_text("summary", self.kit.summary, self.profile_numbers)
        for n, bullet in enumerate(self.kit.bullets, 1):
            where = f"bullet {n}"
            source = self.evidence.get(bullet.source)
            if source is None:
                self._error(where, f"cites evidence '{bullet.source}', which is not in the profile")
            allowed = _numbers(source) if source else self.profile_numbers
            self._resume_text(where, bullet.text, allowed)
        self._email()
        for where, text in self._parts():
            self._placeholders(where, text)
            self._contacts(where, text)
            self._names(where, text)
        return self.issues

    def _parts(self) -> list[tuple[str, str]]:
        kit = self.kit
        bullets = [(f"bullet {n}", b.text) for n, b in enumerate(kit.bullets, 1)]
        return [("summary", kit.summary), *bullets, ("subject", kit.subject), ("email", kit.body)]

    def _add(self, level: str, where: str, message: str) -> None:
        issue = Issue(level=level, where=where, message=message)
        if issue not in self.issues:
            self.issues.append(issue)

    def _error(self, where: str, message: str) -> None:
        self._add("error", where, message)

    def _warn(self, where: str, message: str) -> None:
        self._add("warning", where, message)

    # --- Shape ---

    def _structure(self) -> None:
        for where, text in self._parts():
            if not text.strip():
                self._error(where, "is empty")
        if not 3 <= len(self.kit.bullets) <= 6:
            self._warn("bullets", f"{len(self.kit.bullets)} bullets; 3 to 6 work best")
        if "\n" in self.kit.subject.strip():
            self._error("subject", "must be a single line")
        if len(self.kit.subject) > 90:
            self._warn("subject", f"is long ({len(self.kit.subject)} characters)")
        words = len(self.kit.body.split())
        if words > 250:
            self._warn("email", f"is long ({words} words)")

    def _placeholders(self, where: str, text: str) -> None:
        for pattern in _PLACEHOLDERS:
            for match in re.finditer(pattern, text):
                self._error(where, f"has a placeholder: '{match[0]}'")

    # --- Facts ---

    def _resume_text(self, where: str, text: str, allowed: set[Number]) -> None:
        self._claims(where, text, allowed, hedged=False)

    def _email(self) -> None:
        body = self.kit.body
        for where, text in (("subject", self.kit.subject), ("email", body)):
            for sentence in _sentences(text):
                claims, about_job = _split_claims(sentence)
                if claims:
                    hedged = bool(_HEDGE.search(sentence))
                    self._claims(where, claims, self.profile_numbers, hedged)
                if about_job:
                    known = self.profile_numbers | _numbers(self.job_text)
                    years = self.years | _years(self.job_text)
                    self._numbers_known(where, about_job, known, years)
        company = self.job.fields.company
        if company and not _contains(body, company):
            self._error("email", f"never names the company ({company})")
        if not _contains(body, self.profile.name):
            self._error("email", f"is not signed with your name ({self.profile.name})")
        greeting = _GREETING.match(body)
        if greeting and not _GENERIC_GREETING.search(greeting["name"]):
            names = re.findall(r"[\w'’-]+", greeting["name"])
            unknown = [w for w in names if not _contains(self.job_text, w)]
            if unknown and not _contains(company, greeting["name"]):
                self._error("email", f"greets '{' '.join(names)}', who is not in the posting")

    def _claims(self, where: str, text: str, allowed: set[Number], hedged: bool) -> None:
        """Text that says something about the candidate, so only the profile can back it."""
        self._numbers_known(where, text, allowed, self.years)
        wanted = self.job.fields.required_skills + self.job.fields.nice_skills
        known_tech = {n.lower() for g in GROUPS for n in g}
        claimed = find_skills(text)
        claimed += [
            s for s in wanted if s.lower() not in known_tech and len(s) > 2 and mentions(text, s)
        ]
        for skill in dict.fromkeys(claimed):
            if any(same_skill(skill, s) for s in self.skills) or mentions(self.own_text, skill):
                continue
            if self._part_of_job_name(text, skill):
                continue
            message = f"mentions {skill}, which is not in your profile"
            # A word outside the technology list may be a fair description, such as "API design".
            if hedged or skill.lower() not in known_tech:
                self._warn(where, message)
            else:
                self._error(where, message)

    def _part_of_job_name(self, text: str, skill: str) -> bool:
        """'I am applying for the Kubernetes Engineer role' claims nothing about Kubernetes."""
        for name in (self.job.fields.title, self.job.fields.company):
            if name and mentions(name, skill):
                text = re.sub(re.escape(name), " ", text, flags=re.I)
        return skill not in find_skills(text) and not mentions(text, skill)

    def _numbers_known(
        self, where: str, text: str, allowed: set[Number], years: set[float]
    ) -> None:
        for contact in (_URL, _EMAIL, _PHONE):  # _contacts looks at these
            text = contact.sub(" ", text)
        for name in (self.job.fields.title, self.job.fields.company):
            if name:
                text = re.sub(re.escape(name), " ", text, flags=re.I)

        if _TALK.search(text):
            text = _MINUTES.sub(" ", text)  # "could we talk for 20 minutes" is not a fact

        def check_years(match: re.Match[str]) -> str:
            value = _word_value(match[1])
            if value is None:
                return match[0]
            if value not in years:
                self._error(where, f"says '{match[0]}', which your profile does not support")
            return " "

        text = _YEARS.sub(check_years, text)
        for match in _NUMBER.finditer(text.replace("24/7", " ")):
            if not _supported(_parse(match), allowed):
                self._error(where, f"uses the number '{match[0].strip()}', which is not supported")
        for word in re.findall(r"\b[a-z]+\b", text.lower()):
            value = _WORDS.get(word)
            if (
                value
                and not _supported((value, ""), allowed)
                and not _contains(self.own_text, word)
            ):
                self._warn(where, f"says '{word}'; check that count")

    def _contacts(self, where: str, text: str) -> None:
        known = f"{self.own_text}\n{self.job.posting}\n{self.job.url or ''}".lower()
        for address in _EMAIL.findall(text):
            if address.lower() not in known:
                self._error(where, f"has an unknown email address: {address}")
        for link in _URL.findall(text):
            bare = re.sub(r"^(https?://)?(www\.)?", "", link.lower()).rstrip("/.,;")
            if bare not in known:
                self._error(where, f"has an unknown link: {link}")
        digits = re.sub(r"\D", "", known)
        for phone in _PHONE.findall(_URL.sub(" ", text)):
            if re.sub(r"\D", "", phone) not in digits:
                self._error(where, f"has an unknown phone number: {phone.strip()}")

    def _names(self, where: str, text: str) -> None:
        """Unknown employers are errors. Other unknown capitalised words are worth a look."""
        known = f"{self.own_text}\n{self.job_text}"
        reported: set[str] = set()
        for sentence in _sentences(text):
            for match in _EMPLOYER.finditer(sentence):
                name = re.sub(r"\s+(?:of|and|&)$", "", match["name"])
                words = [w for w in name.split() if w[0].isupper()]
                if all(_ordinary(w) or _contains(known, w) for w in words):
                    continue
                if match[0].startswith(("at ", "joined ")) or _WORKED.search(sentence):
                    reported.update(words)
                    self._error(where, f"names '{name}', which is not in your profile or the job")
        if where in ("subject", "email"):
            text = _GREETING.sub(" ", text)
        for match in re.finditer(r"(?<=[a-z,;:] )[A-Z][\w'’+#-]*", text):
            word = re.sub(r"['’]s$", "", match[0])
            if word not in reported and not _ordinary(word) and not _contains(known, word):
                self._warn(where, f"mentions '{word}'; it is not in your profile or the job")


def _ordinary(word: str) -> bool:
    return word.lower().replace("’", "'") in _ORDINARY


def _contains(text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.I))


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*[-*•])", text) if s.strip()]


def _split_claims(sentence: str) -> tuple[str, str]:
    """Separate what a sentence says about the candidate from what it says about the job.

    In "Your team of 14 ships daily, and I like that", 14 is the company's number.
    """
    # A list under "I have done:" has no "I" of its own but is still a claim.
    if not _FIRST_PERSON.search(sentence) and not re.match(r"\s*[-*•]", sentence):
        return "", sentence
    claims, about_job = [], []
    for clause in _CLAUSE.split(sentence):
        theirs = _SECOND_PERSON.search(clause) and not _FIRST_PERSON.search(clause)
        (about_job if theirs else claims).append(clause)
    return ", ".join(claims), ", ".join(about_job)


def _parse(match: re.Match[str]) -> Number:
    value = float(match["num"].replace(",", "")) * _SCALE.get((match["scale"] or "").lower(), 1)
    return value, "%" if match["pct"] else (match["cur"] or "")


def _numbers(text: str) -> set[Number]:
    found = {_parse(m) for m in _NUMBER.finditer(text)}
    return found | {
        (float(_WORDS[w]), "") for w in re.findall(r"[a-z]+", text.lower()) if w in _WORDS
    }


def _supported(number: Number, allowed: set[Number]) -> bool:
    """Same value and unit. Dropping a currency sign is fine; adding one or losing a % is not."""
    value, unit = number
    return any(v == value and (u == unit or (unit == "" and u != "%")) for v, u in allowed)


def _word_value(word: str) -> float | None:
    if word[0].isdigit():
        return float(word)
    return float(_WORDS[word.lower()]) if word.lower() in _WORDS else None


def _years(text: str) -> set[float]:
    return {v for m in _YEARS.finditer(text) if (v := _word_value(m[1])) is not None}
