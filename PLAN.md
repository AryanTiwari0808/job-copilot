# Plan

One tight loop: add a job, score the fit, build an application kit, save the email as a Gmail draft, track it.
Nothing goes out without the user pressing Send.

| Milestone | What it adds | Built with | Done when |
| --- | --- | --- | --- |
| M0 Setup | Skeleton, profile, demo crew, tests | All of it | `copilot --help` and the tests pass |
| M1 Add a job | `copilot add <link>` and `--paste`, field extraction, duplicate flag | Python, one Brain call | 5 real jobs are stored correctly |
| M2 Score the fit | `copilot score <id>`, `copilot list --sort score` | CrewAI: job analyst | Scores on those 5 jobs look right |
| M3 Application kit | `copilot kit <id>`: summary, bullets, email, then the checker | CrewAI: resume strategist, email writer; checker in Python | Tests prove placeholders and wrong facts are caught |
| M4 Gmail draft | `copilot draft <id>` | Gmail API, `drafts.create` only | The draft appears in Gmail and nothing was sent |
| M5 Tracker | `copilot status`, `copilot today`, weekly count, small Streamlit page | Python | Used for a real week |

Each milestone also adds its API endpoint.

Out of scope for v1: scraping job boards, auto-apply, sending email, resume PDFs, MCP servers, login, hosting.
