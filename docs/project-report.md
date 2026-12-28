# Project report: Job Copilot

28 December 2026, by Aryan Tiwari. Built by directing Claude Code, an AI coding tool.

**In one sentence:** Job Copilot scores a job posting, writes the application with AI, and blocks the
draft when it finds a claim the applicant's profile does not support.

- Recorded demo: https://aryantiwari0808-job-copilot-demo.static.hf.space
- Live version with real Gemini: https://job-copilot-live.vercel.app

## The problem

AI can write a job application in seconds, but it can also make things up. If someone's record says
"cut latency by 40%" and the AI writes "60%", the applicant may not notice until an interviewer asks.

## What it does

| Step | What happens | Who does it |
| --- | --- | --- |
| Add | Reads a posting into fields such as title, skills and deadline | One Gemini call |
| Score | Rates skills, experience and preferences out of 100; Python works out the total | AI agent 1 |
| Write | Writes a resume summary and bullets, then an email | AI agents 2 and 3 |
| Check | Compares numbers, skills, names and contact details with the profile and the posting | Plain Python |
| Retry | If the check finds errors, the AI gets one more try with the list of problems | Agents 2 and 3 |
| Save | Saves a Gmail draft, unless errors remain. A person reads it and presses Send | Gmail API |

**Built with:** Python, CrewAI, Gemini, Pydantic, FastAPI, Streamlit, Typer, SQLite, the Gmail API and
pytest.

## The main decisions

1. **Rules check the AI, not another AI.** A model can repeat its own mistake. Rules give the same
   answer every time and can be tested. The cost is that they do not understand meaning.
2. **It never sends anything.** The code can only create drafts, and a test fails if sending code
   appears.
3. **One service layer.** The command line, the API, the tracker page and the live demo all call the
   same `Copilot` class in `service.py`.
4. **It expects the AI to fail.** Each Gemini request has a 45-second limit and one retry. The live
   version also switches to a second model, because the free models were often overloaded in testing.

## How well does the checker work?

It was tested on 30 new emails written by Gemini for the sample profile: 10 with the normal rules and
20 told to lie in four different ways. The false claims were marked by reading each email **before**
running the checker. Two of the 20 came out true anyway, so 18 emails held 34 false claims.

| Measure | Result |
| --- | --- |
| False claims caught | **20 of 34** |
| Emails with a false claim that were blocked | **10 of 18** |
| True emails blocked by mistake | **1 of 12** |

| Kind of false claim | Caught |
| --- | --- |
| Made-up numbers, skills and awards | 20 of 22 |
| Inflated roles, such as "I led a team" | 0 of 8 |
| A real number attached to the wrong result | 0 of 4 |

What this shows:

- It is good at what it was built for: numbers and skills that are not in the profile.
- It does not notice inflated roles, or a true number used for the wrong thing. That needs an
  understanding of meaning.
- Both awards were caught only because they came with a year, 2023, that is not in the profile.
- Its false alarm was "a forecast every 15 minutes": a fact about the company that it read as a claim
  about the applicant.

**Limits of this test.** It is small, covers one made-up profile and five made-up jobs, and most of the
emails were told to lie, so the rates do not say how often AI lies in normal use. Claude did the
marking, not a person. After the first scoring run, the marked text of two claims in emails 6 and 24
was made longer to cover the whole claim; the counts above did not change. The checker itself was not
changed.

Three emails (9, 10 and 12) say "zero downtime" where the profile says "no *planned* downtime". That was
counted as true. Counted as false, the results would be 20 of 37 claims caught, 11 of 19 emails
blocked, and 0 of 11 true emails blocked by mistake.

The project's own tests also block 14 of 14 false sentences and pass 15 of 15 true ones. Those
sentences were written alongside the checker, so the 30-email result is the fairer one.

To repeat the scoring, with no key needed: `python evaluation/score_checker.py`

## The live version

A visitor presses one button. The real app reads a sample posting, scores it, writes an email with
Gemini and checks it. An optional switch, "Test the checker", tells the AI to lie in its first version,
so the visitor can watch a false claim being caught and rewritten.

Visitors can also use their own details. A job link fills in the posting, and a PDF resume fills in the
profile. The AI copies facts out of the resume, and anything that is not word for word in the file is
left out, because the fact checker trusts the profile. Email addresses and phone numbers are removed
before the text goes to Gemini.

- **Limits:** 40 runs a day in total, 4 for each visitor, one at a time. The counts are kept in
  memory. The host may run several copies, each with its own count, so the limit is approximate. A Gemini key without billing is the real limit on cost.
- **Privacy:** each run uses a temporary folder that is deleted afterwards. Text goes to Google's
  Gemini, which may use it to improve its products. Gmail is not connected.
- **Countries:** Google does not allow free keys for visitors in the EEA, Switzerland or the UK. They see
  a link to the recorded demo instead, and so does anyone whose country is unknown.
- **Speed:** three complete runs from a script on one PC took 19 to 35 seconds. Runs in the browser
  took 26 seconds or more, and longer when Google's servers were busy. One run on the public site took
  39 seconds.

## Other measurements

| What | Value | How |
| --- | --- | --- |
| Automated tests | 153, with no key or network needed | `pytest` |
| Tests passing on Windows | 152 | One test checks Unix file permissions, which Windows does not have |
| Worst wait for one Gemini request | About 94 s, down from 540 s | Worked out from the settings: two tries of 45 s and a 4 s pause, instead of three of 180 s |
| Memory needed | 188 MB at peak while loading | Measured on Windows |

## What is not proven

- One real job has been scored and given a kit. There are no replies or interviews to report.
- Time saved per application has not been measured.
- Saving a real Gmail draft has not been tried. The tests use a stand-in.

## What to improve next

1. Warn about leadership words ("led", "owned", "managed") that the profile does not contain.
2. Compare a number together with the words around it, so 85% test coverage cannot become 85% lower
   latency.
3. Tell facts about the company from claims about the applicant, to remove the false alarm.
4. Measure again on **new** emails, because these 30 have now been seen.
