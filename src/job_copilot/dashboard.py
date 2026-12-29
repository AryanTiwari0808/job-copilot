"""The tracker page. Start it with `copilot ui`."""

from __future__ import annotations

import streamlit as st

from job_copilot.errors import BrainError, CopilotError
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
    """Run an action, then reload the page so every number on it is current.

    If the AI fails, a button repeats the same action. Streamlit runs its callback first on the
    next load, and `main` then finds the action to repeat. A form cannot hold that button.
    """
    try:
        with st.spinner("Working..."):
            action(*args)
    except CopilotError as err:
        st.error(md(str(err)))
        if isinstance(err, BrainError):
            again = {"again": (message, action, *args)}
            st.button("Try again", on_click=st.session_state.update, args=(again,), type="primary")
        return
    st.session_state["done"] = message
    st.rerun()


def add_form(pilot: Copilot, first: bool) -> None:
    with st.expander("Add a job", first).form("add", clear_on_submit=True, border=False):
        url = st.text_input("Link to the posting")
        text = st.text_area("Or paste its text, for pages behind a login", height=140)
        submitted = st.form_submit_button("Add job", type="primary")
    if submitted:
        act("Job added.", pilot.add, url.strip() or None, text.strip() or None)


def today_section(pilot: Copilot) -> None:
    plan = pilot.today()
    steps, progress = st.columns([3, 2], gap="large")
    steps.subheader("Next steps")
    if not plan.items:
        steps.caption("Nothing is waiting for you.")
    for item in plan.items:
        row = steps.container(horizontal=True, horizontal_alignment="distribute", wrap=False)
        row.markdown(f"**{md(item.action)}**  \n{md(item.label)}")
        chosen = {"open": item.job_id, "done": "Job opened below."}
        row.button("Open", f"o{item.job_id}", on_click=st.session_state.update, args=(chosen,))
    progress.subheader("This week")
    done = f"**{plan.week.applied} of {plan.week.goal}** applications, {plan.week.added} jobs added"
    progress.progress(min(1.0, plan.week.applied / plan.week.goal), done)


def jobs_table(jobs: list[Job]) -> None:
    table = {
        "Score": [j.score for j in jobs],
        "Role": [j.fields.title for j in jobs],
        "Company": [j.fields.company for j in jobs],
        "Status": [label(j.status) for j in jobs],
        "Deadline": [j.fields.deadline for j in jobs],
        "Location": [j.fields.location or j.fields.work_mode for j in jobs],
        "Job": [j.id for j in jobs],
        "Duplicate of": [j.duplicate_of for j in jobs],
    }
    table = {name: cells for name, cells in table.items() if any(cells)}
    score = st.column_config.ProgressColumn(format="%d", max_value=100, width="small")
    st.dataframe(table, hide_index=True, column_config={"Score": score})


def fit_tab(pilot: Copilot, job: Job) -> None:
    if a := job.analysis:
        st.metric(f"Fit: {verdict(job.score)}", f"{job.score} / 100")
        for part in ("skills", "experience", "preferences"):
            st.progress(getattr(a, part) / 100, f"{part.capitalize()} {getattr(a, part)}")
        st.markdown(md(a.reason))
        good, bad = st.columns(2)
        good.markdown("**Strengths**\n" + "\n".join(f"- {md(s)}" for s in a.strengths))
        bad.markdown("**Gaps**\n" + "\n".join(f"- {md(g)}" for g in a.gaps))
    name, kind = ("Score again", "secondary") if a else ("Score the fit", "primary")
    if st.button(name, type=kind, key=f"score{job.id}"):
        act("Job scored.", pilot.score, job.id)


def show_issues(checked: CheckedKit) -> None:
    if not checked.issues:
        st.success("Fact check passed. Read it through before you use it.")
    for issue in checked.issues:
        show = st.error if issue.level == "error" else st.warning
        show(md(f"{issue.where} {issue.message}"))


def kit_tab(pilot: Copilot, job: Job) -> None:
    if job.kit is None:
        st.caption("Writes a resume summary, bullets and an email, then checks every claim.")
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
        act("Draft saved. Nothing was sent.", pilot.draft, job.id, to.strip() or None, False, True)
    if second.button("Write a new kit", key=f"rekit{job.id}"):
        act("New kit ready.", pilot.make_kit, job.id)


def track_tab(pilot: Copilot, job: Job) -> None:
    with st.form(f"status{job.id}"):
        chosen = st.selectbox("Status", [*Status], [*Status].index(job.status), format_func=label)
        note = st.text_input("Note (optional)")
        if st.form_submit_button("Update"):
            act("Status updated.", pilot.set_status, job.id, chosen, note.strip() or None)
    for event in reversed(pilot.store.events(job.id)):
        note = f": {md(event.note)}" if event.note else ""
        st.markdown(f"{event.at.astimezone():%d %b %Y, %H:%M} · {label(event.status)}{note}")


def job_section(pilot: Copilot, job: Job) -> None:
    st.subheader(md(job.label))
    f = job.fields
    deadline = f.deadline and f"apply by {f.deadline:%d %b %Y}"
    facts = [label(job.status), f.location, f.work_mode, f.salary, deadline]
    st.caption(md(" · ".join(fact for fact in facts if fact)))
    if job.duplicate_of:
        st.warning(f"This looks like a duplicate of job {job.duplicate_of}.")
    if job.url:
        st.link_button("Open the posting", job.url)
    *tabs, posting = st.tabs(["Fit", "Kit and draft", "Track", "Posting"])
    for show, tab in zip((fit_tab, kit_tab, track_tab), tabs, strict=True):
        with tab:
            show(pilot, job)
    posting.text(job.posting)


def main() -> None:
    st.title("Job Copilot")
    try:
        pilot = Copilot()
        _ = pilot.profile  # fails early if broken; assigned, as Streamlit prints bare values
    except CopilotError as err:
        st.error(md(str(err)))
        st.stop()
    if pilot.settings.brain == "demo":
        st.caption("Demo brain: scores and kits come from keyword rules, not from an AI model.")
    if done := st.session_state.pop("done", None):
        st.toast(done)
    if again := st.session_state.pop("again", None):
        act(*again)
    jobs = pilot.jobs("score")
    add_form(pilot, not jobs)
    if not jobs:
        st.write("Add your first job above. Then score the fit, build a kit and save the draft.")
        st.stop()
    today_section(pilot)
    left, right = st.columns([2, 3], gap="large")
    names = {j.id: f"{j.label} (job {j.id})" for j in jobs}
    with left:
        st.subheader("Jobs")
        jobs_table(jobs)
        job_id = st.selectbox("Open a job", list(names), format_func=names.get, key="open")
    with right:
        job_section(pilot, pilot.store.get(job_id))


main()
