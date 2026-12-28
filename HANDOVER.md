# Handover: Job Copilot

Written 28 December 2026.

## Where things stand

- The app is built: add a job, score it, build a kit, check the facts, save a Gmail draft, track it.
  All 122 tests passed on 28 December.
- The public demo is live: https://huggingface.co/spaces/AryanTiwari0808/job-copilot-demo
- The latest work is on `claude/trusting-einstein-4k8nfd`. **It is not merged into `main`**, which
  still holds only the plan and ignore rules. No pull request is open for it.
- This repository is private, so demo visitors cannot see the code.

| Branch | What it holds |
| --- | --- |
| `claude/trusting-einstein-4k8nfd` | Everything: the app, the demo and this file |
| `claude/awesome-euler-4oxgi3` | The app before the demo was hosted; fully included in the branch above |
| `m0-setup` | An earlier skeleton with a different layout (`src/copilot`); not included |
| `main` | The plan only |

## The demo

- It is a static Hugging Face Space, like the AI surveillance demo: one HTML file, no server, no paid
  hardware.
- It shows a recorded run of the real app with its **offline demo rules, not live Gemini**. The
  Gmail step was a stand-in. The applicant, companies and jobs are made up.
- Every job and fact-checker sentence was clicked through at desktop and phone sizes, with no
  errors. That was the local file. The uploaded copy is identical, but the hosted page has not been
  opened from the build machine.

| File in `demo/` | Role |
| --- | --- |
| `template.html` | Page layout and text. Edit this one |
| `postings/` | The made-up job postings |
| `build.py` | Runs the app and writes `index.html` |
| `index.html` | The built page. Do not edit it by hand |
| `README.md` | The Space's settings and description |

### Update it

1. Edit `template.html`, `postings/` or `build.py`.
2. From the project folder, with the app installed (see [README.md](README.md)), run
   `python demo/build.py`.
3. Open `demo/index.html` in a browser and check it.
4. On the Space, open **Files**, then upload `demo/index.html` (and `demo/README.md` if it changed).

Pushing to GitHub does not update the Space. Uploading in the browser needs no token.

## To do

- [ ] Open the demo link in a private window, then put it on the resume.
- [ ] Delete the Hugging Face token at https://huggingface.co/settings/tokens. The demo stays up.
      Also remove the saved copy from the Claude Code "Default" environment's settings.
- [ ] Merge `claude/trusting-einstein-4k8nfd` into `main`.
- [ ] Decide whether to make this repository public. First check the full git history, on every
      branch, for private details.

## Before an interview

- Say that the demo is a recorded run with offline rules, not a live AI model.
- The fact checker compares words and numbers, not meaning. The demo includes a false sentence that
  it passes, to show this limit.
- Resume bullets, with the evidence for each number, are in
  [docs/project-report.md](docs/project-report.md). Measure again before quoting a number.

Setup, commands and settings are in [README.md](README.md). Milestones are in [PLAN.md](PLAN.md).
