# Handover: Job Copilot

Written 28 December 2026.

## Where things stand

- The app is built: add a job, score it, build a kit, check the facts, save a Gmail draft, track it.
  On Windows 151 of 152 tests pass: `test_token_file_is_private` checks Unix file
  permissions, which Windows does not have.
- The public demo is live: https://huggingface.co/spaces/AryanTiwari0808/job-copilot-demo
- `main` holds everything: the app, the demo and this file.
- This repository is public since 28 December 2026.

The `claude/...` branches are fully included in `main`. `m0-setup` is an earlier skeleton with a
different layout (`src/copilot`) and is not included.

## The demo

- It is a static Hugging Face Space, like the AI surveillance demo: one HTML file, no server, no paid
  hardware.
- It shows a recorded run of the real app with its **offline demo rules, not live Gemini**. The
  Gmail step was a stand-in. The applicant, companies and jobs are made up.
- It opens on an email whose facts a visitor can change. Each false claim the checker catches drops a
  bolt into the "Slide to save draft" control. Below it are the five jobs on a score rail.
- `build.py` runs the real checker on all 288 versions of that email, so the page never guesses a
  result. To offer other facts, edit `FACTS` there.
- Checked on 28 December in the local file: desktop and phone sizes, light and dark, mouse, keyboard
  and reduced motion.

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

## The live version

`live/` runs the real app with Gemini behind one button. It is tested on one PC and **not hosted yet**.
Render's free plan turned out to ask for a card (28 December), so another host may suit better.

1. In [Google AI Studio](https://aistudio.google.com/apikey), create a free key in a new project
   without billing. The page closes itself to visitors in the EEA, Switzerland and the UK, where
   [Google's terms](https://ai.google.dev/gemini-api/terms) require a paid key.
2. Sign in to [Render](https://render.com) with GitHub, choose **New > Blueprint**, pick this
   repository, and paste the key when asked.
3. Open it. If it says the live AI isn't open in a country where it should be, Render is not sending
   the `cf-ipcountry` header.
4. Put its address in `LIVE_URL` in `demo/build.py`, run `python demo/build.py`, and
   upload `demo/index.html` to the Space.

## To do

- [ ] Host the live version (above).
- [ ] Put the demo on the resume: https://aryantiwari0808-job-copilot-demo.static.hf.space
- [ ] Delete the Hugging Face token made for the cloud session, at
      https://huggingface.co/settings/tokens, and its saved copy in the Claude Code "Default"
      environment's settings. This PC's `hf` login may use the same token.
- [ ] Improve the checker, then test it on new emails: see "What to improve next" in
      [docs/project-report.md](docs/project-report.md).

Setup, commands and settings are in [README.md](README.md). Milestones are in [PLAN.md](PLAN.md).
