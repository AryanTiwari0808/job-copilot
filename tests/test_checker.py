"""M3's promise: placeholders and wrong facts are caught, and honest kits pass."""

from __future__ import annotations

from datetime import date

import pytest

from job_copilot.checker import check_kit
from job_copilot.models import Bullet

TODAY = date(2026, 6, 1)


def errors(kit, job, profile):
    return [
        f"{i.where} {i.message}" for i in check_kit(kit, job, profile, TODAY) if i.level == "error"
    ]


def test_an_honest_kit_passes(good_kit, job, profile):
    assert errors(good_kit, job, profile) == []


@pytest.mark.parametrize(
    "text",
    [
        "Hi [Hiring Manager],",
        "I saw this on {{source}}.",
        "I admire <Company Name> a lot.",
        "My notice period is TBD.",
        "Best, Your Name",
        "Insert achievement here.",
        "I found it on ____.",
        "It pays XX.",
    ],
)
def test_placeholders_are_errors(text, good_kit, job, profile):
    good_kit.body += "\n" + text
    assert any("placeholder" in e for e in errors(good_kit, job, profile))


@pytest.mark.parametrize(
    "sentence",
    [
        "I have 8 years of experience.",
        "I have ten years of experience.",
        "I cut costs by 60%.",
        "I led a team of 14.",  # the posting's number, claimed as the candidate's
        "I saved the company $2 million.",  # 2 million were events
        "I raised coverage to 85 services.",  # 85 was a percentage
        "I run Kubernetes clusters.",
        "I would bring strong Kafka skills to your team.",
        "I know not only Kubernetes but also Docker.",
        "I worked at Google on search.",
        "I joined Stripe in 2022.",
        "Write to me at maya@other.example.",
        "My site is https://maya.example.net.",
        "Call me on +1 555 987 6543.",
    ],
)
def test_wrong_facts_in_the_email_are_errors(sentence, good_kit, job, profile):
    good_kit.body = good_kit.body.replace("I would be glad to talk.", sentence)
    assert errors(good_kit, job, profile)


@pytest.mark.parametrize(
    "sentence",
    [
        "I have five years of experience.",
        "I have 5+ years of experience.",
        "I have spent 4 years at Northwind Labs.",  # tenure, worked out from the dates
        "I raised test coverage from 35% to 85 percent.",
        "Could we talk for 15-20 minutes next week? I am free for a 30-minute call.",
        "I bring 4+ years of Python.",
        "I moved a dozen services to Docker.",
        "I haven't used Kafka yet.",
        "You ask for 4+ years of backend work.",
        "The role lists Kubernetes and Kafka.",
        "I am free on Monday or Tuesday.",
        "My code is at github.com/example-maya and https://github.com/example-maya/tidewatch.",
        "Reach me at maya.rao@example.com or +1 555 0100.",
        "I have been on call 24/7.",
        "I studied at Example University.",
    ],
)
def test_true_or_harmless_sentences_pass(sentence, good_kit, job, profile):
    good_kit.body = good_kit.body.replace("I would be glad to talk.", sentence)
    assert errors(good_kit, job, profile) == []


def test_bullet_must_cite_real_evidence(good_kit, job, profile):
    good_kit.bullets[0] = Bullet(text="Cut p95 API latency by 40%", source="E9.9")
    assert any("E9.9" in e for e in errors(good_kit, job, profile))


def test_bullet_may_not_borrow_a_number_from_other_evidence(good_kit, job, profile):
    good_kit.bullets[0] = Bullet(text="Cut p95 API latency by 85%", source="E1.2")
    assert any("85%" in e for e in errors(good_kit, job, profile))


def test_bullet_and_summary_may_not_claim_a_missing_skill(good_kit, job, profile):
    good_kit.bullets[2].text = "Moved 12 services to Kubernetes on AWS"
    good_kit.summary = "Backend engineer skilled in Kafka."
    found = errors(good_kit, job, profile)
    assert any("bullet 3 mentions Kubernetes" in e for e in found)
    assert any("summary mentions Kafka" in e for e in found)


def test_skill_in_the_job_title_is_not_a_claim(good_kit, job, profile):
    job.fields.title = "Kubernetes Engineer"
    good_kit.subject = "Kubernetes Engineer: Maya Rao"
    good_kit.body = good_kit.body.replace("Senior Backend Engineer", "Kubernetes Engineer")
    assert errors(good_kit, job, profile) == []
    good_kit.body += "\nI have run Kubernetes for a long time."
    assert errors(good_kit, job, profile)


def test_wrong_greeting_company_and_signature(good_kit, job, profile):
    good_kit.body = (
        good_kit.body.replace("Hi Jonas", "Dear Ms. Sarah Lee")
        .replace("Harbor Analytics", "Harbour Analysis")
        .replace("Maya Rao", "Maya Roy")
    )
    found = " | ".join(errors(good_kit, job, profile))
    assert "Sarah" in found and "never names the company" in found and "not signed" in found


@pytest.mark.parametrize(
    "greeting", ["Hello,", "Dear Hiring Team,", "Hi Harbor Analytics team,", "Dear Mr. Weber,"]
)
def test_ordinary_greetings_pass(greeting, good_kit, job, profile):
    good_kit.body = good_kit.body.replace("Hi Jonas,", greeting)
    assert errors(good_kit, job, profile) == []


def test_empty_parts_are_errors(good_kit, job, profile):
    good_kit.summary = " "
    good_kit.subject = ""
    found = errors(good_kit, job, profile)
    assert "summary is empty" in found and "subject is empty" in found


def test_degree_and_internship_words_need_no_warning(good_kit, job, profile):
    good_kit.summary = "Engineer with a Bachelor of Science and an Internship in backend work."
    messages = [i.message for i in check_kit(good_kit, job, profile, TODAY)]
    assert not any("Bachelor" in m or "Internship" in m for m in messages)


def test_unknown_names_get_a_warning(good_kit, job, profile):
    good_kit.body = good_kit.body.replace("I would be glad", "Like Zendaya, I would be glad")
    warnings = [i.message for i in check_kit(good_kit, job, profile, TODAY) if i.level == "warning"]
    assert any("Zendaya" in w for w in warnings)
