---
title: Job Copilot Demo
emoji: 📝
colorFrom: red
colorTo: gray
sdk: static
app_file: index.html
pinned: false
short_description: Try to lie in a job email. The fact checker locks it
---

# Job Copilot demo

Job Copilot scores a job posting against your profile, writes a resume summary, bullets and an
email, checks each claim, and saves the email as a Gmail draft. It never sends anything.

**Try it:** tap a marked fact in the email to change it, then slide to save the draft. Each false
claim the checker catches drops a bolt that stops the slider. One lie gets through, and the page
says why. Below that, drag the knob along the score rail to compare five jobs.

The applicant, companies and jobs are made up. The results were recorded by running the real app
with its offline demo rules, not a live AI model, and the checker ran on every version of the email
you can make. The page is one HTML file: it needs no login or key, and it sends no data anywhere.

**Built with:** Python, CrewAI, Gemini, FastAPI, Streamlit, SQLite and the Gmail API, by
[Aryan Tiwari](https://github.com/AryanTiwari0808).
