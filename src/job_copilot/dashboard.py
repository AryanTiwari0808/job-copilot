"""The tracker page. Start it with `copilot ui`."""

from __future__ import annotations

import streamlit as st

from job_copilot.errors import CopilotError
from job_copilot.models import Bullet, CheckedKit, Job, Kit, Status
from job_copilot.service import Copilot, verdict

st.set_page_config(page_title="Job Copilot", layout="wide")


def label(status: Status) -> str:
    return status.value.replace("_", " ").capitalize()


def md(text: str) -> str:
    """Show text from a posting or a model as written, not as Markdown."""
    for char in "\\`*_{}[]()#+-!|<>$~:":
        text = text.replace(char, "\\" + char)
    return text


def act(message: str, action, *args) -> None:
    """Run an action, then reload the page so every number on it is current."""
    try:
        with st.spinner("Working..."):
            action(*args)
    except CopilotError as err:
        st.error(md(str(err)))
        return
    st.session_state["done"] = message
    st.rerun()


def add_form(pilot: Copilot) -> None:
    with st.sidebar.form("add", clear_on_submit=True):
        st.subheader("Add a job")
        url = st.text_input("Link")
        text = st.text_area("Or paste the posting", height=160)
        if st.form_submit_button("Add job", type="primary"):
            act("Job added.", pilot.add, url.strip() or None, text.strip() or None)


def today_section(pilot: Copilot) -> None:
    plan = pilot.today()
    week = plan.week
    left, middle, right = st.columns(3)
    left.metric("Applied this week", f"{week.applied} of {week.goal}")
    middle.metric("Added this week", week.added)
    right.metric("Waiting for you", len(plan.items))
    st.progress(min(1.0, week.applied / week.goal))
    st.subheader("Next steps")
    if not plan.items:
        st.write("Nothing waiting. Add a job from the sidebar.")
    for item in plan.items:
        st.markdown(f"**{md(item.label)}** (job {item.job_id}): {md(item.action)}")


def jobs_table(jobs: list[Job]) -> None:
    rows = [
        {
            "Job": j.id,
            "Score": j.score,
            "Role": j.fields.title,
            "Company": j.fields.company,
            "Location": j.fields.location or j.fields.work_mode,
            "Status": label(j.status),
            "Deadline": j.fields.deadline,
            "Duplicate of": j.duplicate_of,
        }
        for j in jobs
    ]
    if not any(j.duplicate_of for j in jobs):
        rows = [{k: v for k, v in row.items() if k != "Duplicate of"} for row in rows]
    st.dataframe(rows, hide_index=True, width="stretch")


def fit_tab(pilot: Copilot, job: Job) -> None:
    if job.analysis:
        a = job.analysis
        st.metric("Fit", f"{job.score} / 100", verdict(job.score), delta_color="off")
        st.caption(f"Skills {a.skills} · Experience {a.experience} · Preferences {a.preferences}")
        st.markdown(md(a.reason))
        good, bad = st.columns(2)
        good.markdown("**Strengths**\n" + "\n".join(f"- {md(s)}" for s in a.strengths))
        bad.markdown("**Gaps**\n" + "\n".join(f"- {md(g)}" for g in a.gaps))
    if st.button("Score again" if job.analysis else "Score the fit", key=f"score{job.id}"):
        act("Job scored.", pilot.score, job.id)


def show_issues(checked: CheckedKit) -> None:
    if not checked.issues:
        st.success("Fact check passed. Read it through before you use it.")
    for issue in checked.issues:
        show = st.error if issue.level == "error" else st.warning
        show(md(f"{issue.where} {issue.message}"))


def kit_tab(pilot: Copilot, job: Job) -> None:
    if job.kit is None:
        if st.button("Build the kit", type="primary", key=f"kit{job.id}"):
            act("Kit ready.", pilot.make_kit, job.id)
        return
    checked = pilot.get_kit(job.id)
    show_issues(checked)
    version = hash(job.kit.model_dump_json())  # new widgets when the stored kit changes
    with st.form(f"kit{job.id}-{version}"):
        summary = st.text_area("Resume summary", job.kit.summary)
        bullets = [
            Bullet(text=st.text_area(f"Bullet {n} (from {b.source})", b.text), source=b.source)
            for n, b in enumerate(job.kit.bullets, 1)
        ]
        subject = st.text_input("Email subject", job.kit.subject)
        body = st.text_area("Email", job.kit.body, height=320)
        if st.form_submit_button("Save and check again"):
            kit = Kit(summary=summary, bullets=bullets, subject=subject, body=body)
            act("Kit saved.", pilot.save_kit, job.id, kit)

    to = st.text_input("Send to", job.fields.contact_email or "", key=f"to{job.id}")
    first, second = st.columns(2)
    name = "Save another Gmail draft" if job.draft_id else "Save as Gmail draft"
    if first.button(name, type="primary", disabled=bool(checked.errors), key=f"draft{job.id}"):
        done = "Draft saved in Gmail. Nothing was sent."
        act(done, pilot.draft, job.id, to.strip() or None, False, True)
    if second.button("Write a new kit", key=f"rekit{job.id}"):
        act("New kit ready.", pilot.make_kit, job.id)


def track_tab(pilot: Copilot, job: Job) -> None:
    options = list(Status)
    with st.form(f"status{job.id}"):
        chosen = st.selectbox("Status", options, options.index(job.status), format_func=label)
        note = st.text_input("Note (optional)")
        if st.form_submit_button("Update"):
            act("Status updated.", pilot.set_status, job.id, chosen, note.strip() or None)
    for event in reversed(pilot.store.events(job.id)):
        note = f": {md(event.note)}" if event.note else ""
        st.markdown(f"{event.at.astimezone():%d %b %Y, %H:%M} · {label(event.status)}{note}")


def main() -> None:
    st.title("Job Copilot")
    try:
        pilot = Copilot()
        # Reports a missing or broken profile up front. Assigned, because Streamlit prints
        # any bare expression on the page.
        _ = pilot.profile
    except CopilotError as err:
        st.error(md(str(err)))
        st.stop()
    if pilot.settings.brain == "demo":
        st.info("Demo brain: scores and kits come from keyword rules, not from an AI model.")
    if done := st.session_state.pop("done", None):
        st.toast(done)
    add_form(pilot)
    today_section(pilot)

    st.subheader("Jobs")
    jobs = pilot.jobs("score")
    if not jobs:
        st.write("No jobs yet.")
        return
    jobs_table(jobs)
    names = {j.id: f"{j.label} (job {j.id})" for j in jobs}
    job_id = st.selectbox("Open a job", list(names), format_func=names.get)
    job = pilot.store.get(job_id)
    if job.duplicate_of:
        st.warning(f"This looks like a duplicate of job {job.duplicate_of}.")
    if job.url:
        st.link_button("Open the posting", job.url)
    fit, kit, track, posting = st.tabs(["Fit", "Kit and draft", "Track", "Posting"])
    with fit:
        fit_tab(pilot, job)
    with kit:
        kit_tab(pilot, job)
    with track:
        track_tab(pilot, job)
    with posting:
        st.text(job.posting)


main()
