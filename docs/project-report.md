# Project report: Job Copilot

Measured on 27 December 2026, on a Linux cloud machine. Re-measure before you quote a number.

## What it does, and how

Applying for jobs means repeating the same steps, and AI-written applications can contain false claims. This tool handles the steps and checks the claims.

1. **Add.** One Gemini call turns a posting into fields such as title, skills and deadline.
2. **Score.** Agent 1, a job analyst, rates the fit. Python computes the total.
3. **Kit.** Agent 2 writes the resume summary and bullets. Agent 3 writes the email.
4. **Check.** Plain Python rules compare the kit with your profile and the posting. If there are errors, the agents get one retry. Remaining errors block the draft unless you use `--force`.
5. **Draft and track.** The email becomes a Gmail draft. You press Send yourself.

**Stack:** Python, CrewAI, Gemini (`google-genai`), Pydantic, FastAPI, Typer, Streamlit, SQLite through `sqlite3`, the Gmail API and pytest. Claude is an optional second model.

## Resume bullets

Formula: accomplished [X], as measured by [Y], by doing [Z].

**Title:** Job Copilot: AI job-application assistant with a rule-based fact checker (Python, CrewAI, Gemini, FastAPI, SQLite)

**1. Blocked all 14 false claims and accepted all 15 true sentences in the project's test set by building a rule-based fact checker in plain Python that compares AI-written emails with the user's profile.**
- Evidence: `pytest tests/test_checker.py`
- Say this if asked: "The test sentences were written alongside the checker. It is a test result, not an accuracy rate."

**2. Cut the worst-case wait for one Gemini request by 78% (540 s to 120 s, calculated from timeout settings) by replacing 3 silent tries of 180 s with 4 tries of 30 s across 3 models.**
- Evidence: `GEMINI_TIMEOUT` and `_generate` in `brain.py`; `git show 5076bfd` has the old settings
- Say this if asked: "This is the limit when the model stalls. Normal answers did not become 78% faster."

**3. Delivered one job-application workflow through 15 commands, 14 FastAPI endpoints and a Streamlit page, checked by 135 passing tests, by keeping all logic in one Python service layer over SQLite and 3 CrewAI agents.**
- Evidence: `cli.py`, `api.py`, `service.py`, `crew.py`; `pytest`
- Say this if asked: "The three interfaces are thin. They all call the same `Copilot` class."

**4. Kept all 135 test cases free of API keys and paid calls, finishing in under 30 seconds, by using an offline stand-in model and a fake Gmail.**
- Evidence: `pytest`; `demo.py`; `tests/conftest.py`
- Say this if asked: "The tests check my code. They do not check how good Gemini's writing is."

**5. Limited Gmail use to 1 write action, creating a draft, by leaving out all sending code and adding a test that fails if any appears.**
- Evidence: `gmail.py`; `pytest tests/test_gmail.py`
- Say this if asked: "Google's permission would also allow sending. The limit is in my code."

**Recommended set: 1, 2 and 3.** They show checking, reliability and structure.

## Facts

| Figure | Value | How measured | Re-measure |
| --- | --- | --- | --- |
| Tests | 135 cases from 68 functions, all pass | Full run | `pytest` |
| False claims blocked | 14 of 14 | Ran each test sentence | `pytest tests/test_checker.py` |
| True sentences accepted | 15 of 15 | Same | Same |
| Placeholders blocked | 8 of 8 | Same | Same |
| Time for one fact check | 6.8 ms median | 2,000 runs on the sample kit | Time `check_kit` in a loop |
| Commands | 15 | Counted in the Typer app | `copilot --help` |
| API endpoints | 14 on 10 paths | Counted in the FastAPI app | `copilot serve`, open `/docs` |
| Agents | 3 | Read `crew.py` | Same |
| Worst wait, one request | 540 s to 120 s | 3 × 180 and 4 × 30, from settings | Read `brain.py` and git history |

The 540 s leaves out short pauses between tries. I also ran the new setup against a stalled local server with a 2-second limit: it made 4 tries and stopped after 8.0 s. Building a kit makes 2 to 4 model requests, so its total wait can be longer than 120 s.

**One observation, not a benchmark.** On your PC, `copilot check` showed `gemini-3.8-flash` failing with error 504 after 178.9 s. `gemini-3.5-flash-lite` answered in 2.3 s at low effort, and in 6.9 s at medium effort including one retry. Each was run once.

## Corrections

| Do not say | Say |
| --- | --- |
| SQLAlchemy | SQLite, through Python's `sqlite3` module |
| "Develop a multi-agent platform" | "Built a job-application assistant with 3 AI agents" |
| "Safety rules enforced in code" | "A fact checker blocks unsupported claims; the tool only creates drafts" |
| LangChain, Docker, PostgreSQL, Selenium | Nothing: this project does not use them |
| "Sends applications" or "auto-applies" | "Prepares an email draft for review" |
| "100% accurate" or "stops hallucinations" | "Blocked 14 of 14 false claims in its test set" |
| "Deployed", "production-ready" or "used by N people" | "Runs locally, for one user" |
| "78% faster" | "78% shorter worst-case wait" |
| "Trained a model" | "Used the Gemini API" |
| "Got me interviews" | Nothing, until the log below has results |

Python, FastAPI, Pydantic, SQLite and Gemini are correct. If a demo page goes online, call it "a demo with made-up data".

The checker trusts your profile. Your real kit passed with SQLAlchemy in it because the profile said so. Fix the profile first, using `docs/profile-entry.yaml`, then rebuild the kit.

## About the AI help

Claude Code wrote the code under your direction, and the git history shows it. Learn the code before you claim it. Start with `service.py`, `checker.py`, `brain.py` and `store.py`. Honest wording: "I built this by directing Claude Code. I set the goals and rules and tested it on my PC, and I can explain how it works." Say only the parts that are true for you.

## Limits and what is unmeasured

- The checker compares words and numbers, not meaning. I tried "I cut database costs by 40%", which is false for the sample profile. It passed, because 40% appears there for something else.
- There is no accuracy figure on new, real emails.
- One real job has been scored and given a kit with Gemini. There are no job outcomes yet.
- Time saved per application is not measured.
- I found no record of a real Gmail draft or a real Claude run. Tests use stand-ins for both.

Fill this in for 10 applications. "Errors you found" means false claims the checker missed.

| # | Date | Score | Minutes by hand (estimate) | Minutes with tool | Checker errors | Errors you found | Reply? | Interview? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | | | | | | | | |
| 2 | | | | | | | | |
| 3 | | | | | | | | |
| 4 | | | | | | | | |
| 5 | | | | | | | | |
| 6 | | | | | | | | |
| 7 | | | | | | | | |
| 8 | | | | | | | | |
| 9 | | | | | | | | |
| 10 | | | | | | | | |

## Likely interview questions

1. **Why not let the AI check itself?** "A model can repeat its own mistake. Fixed rules give the same answer each time and can be tested. The cost is that they miss meaning."
2. **Why `sqlite3` and not SQLAlchemy?** "There are two tables and one user. Plain SQL was enough and saved a dependency."
3. **What happens when Gemini is down?** "Each try stops at 30 seconds. If my chosen model fails twice, the app tries two other models. If all fail, the user sees a clear error and a Try again button."
4. **Do you need three agents?** "Not strictly. Separate roles keep each prompt short. I have not measured them against a single prompt."
5. **How much did AI write?** "Claude Code wrote the code and I directed it. Pick any part and I will explain it." Only say this once you can.

## What sources say

I could not open these pages from this machine. I read search extracts only, so open each link before quoting it.

- **The XYZ formula.** [An Inc. article hosted by UT Austin's law school](https://law.utexas.edu/wp-content/uploads/sites/44/2020/09/Google-Recruiters-Say-Using-the-X-Y-Z-Formula-on-Your-Resume-Will-Improve-Your-Odds-of-Getting-Hired-at-Google-_-Inc.com_.pdf) gives Google's wording: "Accomplished [X] as measured by [Y], by doing [Z]." The formula is credited to Laszlo Bock, Google's former head of People Operations, in his 2014 post "My Personal Formula for a Winning Resume" ([copy at Cal State LA](https://www.calstatela.edu/sites/default/files/formula_for_a_winning_resume.docx)).
- **AI help.** [The University of Washington's career centre](https://careers.uw.edu/channels/ai-for-career-development/) says you must still be able to explain your work. [OfferZen](https://docs.offerzen.com/en/articles/14133893-how-to-navigate-ai-during-the-interview-process), a hiring company, says you must be able to explain every line. [Manchester's careers service](https://www.careers.manchester.ac.uk/applicationsinterviews/faqs/ai/) says some employers ask you to disclose AI use.
- **Not found.** I found no proof that the formula raises interview rates, and no general rule that AI help must be stated on a resume.
