---
title: Job Copilot Demo
emoji: 📝
colorFrom: green
colorTo: gray
sdk: static
app_file: index.html
pinned: false
short_description: Scores jobs, drafts applications, checks every claim
---

# Job Copilot demo

Job Copilot scores a job posting against your profile, writes a resume summary, bullets and an
email, checks each claim, and saves the email as a Gmail draft. It never sends anything.

**Try it:** open a job to see its score and application kit, then tap the sentences in the fact
checker to see which ones it blocks.

The applicant, companies and jobs are made up. The results were recorded by running the real app
with its offline demo rules, not a live AI model. The page is one HTML file: it needs no login or
key, and it sends no data anywhere.

**Built with:** Python, CrewAI, Gemini, FastAPI, Streamlit, SQLite and the Gmail API, by
[Aryan Tiwari](https://github.com/AryanTiwari0808).
