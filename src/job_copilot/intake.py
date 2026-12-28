"""Turn a link or pasted text into clean posting text, and spot duplicates."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

from .errors import CopilotError
from .models import Job, JobFields

MIN_CHARS = 200
MAX_CHARS = 60_000
MAX_BYTES = 5_000_000
PASTE_HINT = "Open it in your browser, copy the text, and use `copilot add <link> --paste`."

_TRACKING = re.compile(
    r"^(utm_.*|gclid|fbclid|msclkid|mc_[ce]id|trk|trackingid|refid|ref|src|source|gh_src"
    r"|lever-source.*|lever-origin)$",
    re.I,
)


def check_url(url: str) -> str:
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CopilotError(f"That is not a web link: {url!r}. It should start with https://")
    return url


def url_key(url: str) -> str:
    """The same posting reached through different links gets the same key."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host += f":{parts.port}"
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k))
    return urlunsplit(("", host, parts.path.rstrip("/"), urlencode(query), "")).removeprefix("//")


def fetch(url: str, client: httpx.Client | None = None) -> str:
    """Download a page the user pointed at. One page only; this never crawls."""
    own = client is None
    client = client or httpx.Client(
        follow_redirects=True,
        timeout=20,
        headers={"User-Agent": "job-copilot/0.1", "Accept": "text/html,application/xhtml+xml"},
    )
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            kind = response.headers.get("content-type", "text/html")
            if "html" not in kind and "text/plain" not in kind:
                raise CopilotError(f"That link is a {kind} file, not a web page. {PASTE_HINT}")
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise CopilotError(f"That page is too large to read. {PASTE_HINT}")
            return bytes(body).decode(response.encoding or "utf-8", errors="replace")
    except httpx.HTTPStatusError as err:
        raise CopilotError(f"The site answered {err.response.status_code}. {PASTE_HINT}") from err
    except (httpx.HTTPError, httpx.InvalidURL) as err:
        raise CopilotError(f"Could not open the link ({err}). {PASTE_HINT}") from err
    finally:
        if own:
            client.close()


def html_to_text(html: str) -> str:
    """Prefer the page's own JobPosting data; otherwise use its visible text."""
    soup = BeautifulSoup(html, "html.parser")
    structured = _job_posting(soup)
    if structured:
        return clean(structured)
    title = soup.title.get_text(strip=True) if soup.title else ""
    for tag in soup(
        ["script", "style", "noscript", "template", "svg", "nav", "footer", "header", "form"]
    ):
        # A <header> inside the main content often holds the job title.
        if tag.name == "header" and tag.find_parent(["main", "article"]):
            continue
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    text = root.get_text("\n")
    if len(clean(text)) < MIN_CHARS and soup.body:
        text = soup.body.get_text("\n")
    return clean(f"{title}\n{text}")


def _job_posting(soup: BeautifulSoup) -> str | None:
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "", strict=False)
        except ValueError:
            continue
        for node in _nodes(data):
            kinds = node.get("@type")
            if "JobPosting" in (kinds if isinstance(kinds, list) else [kinds]):
                text = _posting_text(node)
                if len(text) >= MIN_CHARS:
                    return text
    return None


def _nodes(data: object) -> Iterable[dict]:
    if isinstance(data, list):
        for item in data:
            yield from _nodes(item)
    elif isinstance(data, dict):
        yield data
        yield from _nodes(data.get("@graph", []))


def _names(value: object) -> str:
    """Flatten schema.org values such as {'name': 'Acme'} or an address to readable text."""
    if isinstance(value, dict):
        parts = [_names(v) for k, v in value.items() if not k.startswith("@")]
        return ", ".join(p for p in parts if p)
    if isinstance(value, list):
        return "; ".join(p for p in map(_names, value) if p)
    return "" if value is None else str(value)


def _posting_text(node: dict) -> str:
    org = node.get("hiringOrganization")
    company = org.get("name") if isinstance(org, dict) else org
    lines = {
        "Title": node.get("title"),
        "Company": company,
        "Location": _names(node.get("jobLocation")),
        "Work mode": "remote" if node.get("jobLocationType") == "TELECOMMUTE" else None,
        "Salary": _names(node.get("baseSalary")),
        "Employment type": _names(node.get("employmentType")),
        "Apply by": node.get("validThrough"),
    }
    head = "\n".join(f"{k}: {v}" for k, v in lines.items() if v)
    body = "\n".join(
        BeautifulSoup(_names(node.get(key)), "html.parser").get_text("\n")
        for key in ("description", "responsibilities", "qualifications", "skills")
        if node.get(key)
    )
    # Some sites escape the HTML twice.
    if re.search(r"</?(p|li|ul|div|br)\b", body):
        body = BeautifulSoup(body, "html.parser").get_text("\n")
    return f"{head}\n\n{body}"


def clean(text: str) -> str:
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def check_posting(text: str, from_link: bool) -> str:
    text = clean(text)
    if len(text) < MIN_CHARS:
        if from_link:
            raise CopilotError(
                f"That page shows almost no text; it may need a login or JavaScript. {PASTE_HINT}"
            )
        raise CopilotError(f"That is too short for a job posting ({len(text)} characters).")
    if len(text) > MAX_CHARS:
        raise CopilotError(
            f"That is {len(text):,} characters; a posting should be under {MAX_CHARS:,}. "
            "Paste only the posting itself."
        )
    return text


def ground(fields: JobFields, posting: str) -> JobFields:
    """Drop contact details that are not in the posting: a wrong address is worse than none."""
    haystack = posting.lower()
    update: dict[str, None] = {}
    email = (fields.contact_email or "").strip().lower()
    if email and not re.search(rf"(?<![\w.+-]){re.escape(email)}(?![\w-])", haystack):
        update["contact_email"] = None
    if fields.contact_name and fields.contact_name.lower() not in haystack:
        update["contact_name"] = None
    return fields.model_copy(update=update)


def _norm(text: str | None) -> str:
    text = re.sub(r"\((?:m|f|w|d|x|/|\s)+\)", " ", (text or "").lower())
    text = re.sub(r"\b(inc|llc|ltd|gmbh|corp|co|limited|pvt)\b\.?", " ", text)
    return " ".join(re.findall(r"\w+", text))


def find_duplicate(fields: JobFields, posting: str, jobs: Iterable[Job]) -> Job | None:
    """Same text, or same company and title without clearly different locations."""
    for job in jobs:
        if _norm(job.posting) == _norm(posting):
            return job
        title, company = _norm(fields.title), _norm(fields.company)
        if (
            title
            and company
            and (title, company) == (_norm(job.fields.title), _norm(job.fields.company))
        ):
            here, there = _norm(fields.location), _norm(job.fields.location)
            if not here or not there or here in there or there in here:
                return job
    return None
