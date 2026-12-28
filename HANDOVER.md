# Handover: Job Copilot

Written 28 December 2026.

## Where things stand

- The app is built: add a job, score it, build a kit, check the facts, save a Gmail draft, track it.
  On Windows 152 of 153 tests pass: `test_token_file_is_private` checks Unix file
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

https://job-copilot-live.vercel.app runs the real app with Gemini behind one button. It is on Vercel's free Hobby plan, which
needed no card. Pushing to GitHub does not update it; the commands are in [README.md](README.md).

- The key is stored in the Vercel project under **Settings > Environment Variables**.
- Vercel may run several copies of the app, and each counts its own runs, so the daily limit is
  approximate. The key has no billing, so it cannot cost money.
- Render was tried first and asked for a card.

## To do

- [ ] Upload the new `demo/index.html`, which links to the live version, to the Space.
- [ ] Put the demo on the resume: https://aryantiwari0808-job-copilot-demo.static.hf.space
- [ ] Delete the Hugging Face token made for the cloud session, at
      https://huggingface.co/settings/tokens, and its saved copy in the Claude Code "Default"
      environment's settings. This PC's `hf` login may use the same token.
- [ ] Improve the checker, then test it on new emails: see "What to improve next" in
      [docs/project-report.md](docs/project-report.md).

Setup, commands and settings are in [README.md](README.md). Milestones are in [PLAN.md](PLAN.md).
