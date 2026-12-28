# Job Copilot

Job Copilot helps you apply for jobs. Give it a job link: it tells you if the job is worth applying
for, writes your resume points and email, saves the email as a Gmail draft, and tracks it. AI can make
things up, so every draft is checked against your real profile first. **Nothing is ever sent for you.**
You press Send in Gmail.

**Demo:** https://aryantiwari0808-job-copilot-demo.static.hf.space (a recorded run)

**Live version:** https://job-copilot-live.vercel.app (real Gemini, limited runs)

**How well does the fact checker work?** On 30 new AI-written emails it caught 20 of 34 false claims.
It is good at made-up numbers and skills, and misses inflated roles. See the
[project report](docs/project-report.md).

```
copilot add <link>  →  copilot score 1  →  copilot kit 1  →  copilot draft 1  →  copilot today
```

## Try it in two minutes

Needs Python 3.11 to 3.13. No key or account is needed for the demo.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
copilot demo                     # the whole loop on a made-up job, offline
```

The demo uses simple keyword rules in place of an AI model, so its scores and texts are basic.

## Set it up for yourself

1. Run `copilot init`, then replace the example values in `profile.yaml` with your own. A kit may
   only claim what is in this file, so include your real achievements with their numbers.
2. Give the tool access to Gemini: create a key in
   [Google AI Studio](https://aistudio.google.com/apikey), copy `.env.example` to `.env`, and paste
   the key after `GEMINI_API_KEY=`.
3. Connect Gmail (below) when you want drafts. Everything else works without it.

### Connect Gmail

1. In the [Google Cloud console](https://console.cloud.google.com/), create a project and enable
   the **Gmail API**.
2. Set up the OAuth consent screen as **External** and add your own address as a test user.
3. Create an OAuth client of type **Desktop app**, download its JSON file, and save it in this
   folder as `client_secret.json`.
4. Run `copilot gmail-login` and approve access in the browser.

While the consent screen is in testing mode, Google ends the sign-in after 7 days. Run
`copilot gmail-login` again when that happens.

Google has no permission that covers drafts only. The one used here (`gmail.compose`) would also
allow sending, but this code only calls `drafts.create`, and a test fails if sending code appears.

## Commands

| Command | What it does |
| --- | --- |
| `copilot add <link>` | Read a posting, store its details, flag likely duplicates |
| `copilot add [link] --paste` | The same from pasted text, for pages behind a login |
| `copilot list --sort score` | List jobs; also `--status applied`, `--min-score 70` |
| `copilot show <id>` | Details, score and history; `--posting` adds the full text |
| `copilot edit <id> --company "Acme"` | Correct a field that was read wrongly |
| `copilot score <id>` | Score the fit from 0 to 100, with strengths and gaps |
| `copilot kit <id>` | Write the resume summary, bullets and email, then check the facts |
| `copilot kit <id> --edit` | Edit the kit in your editor and check it again (`--show` prints it) |
| `copilot draft <id>` | Save the email as a Gmail draft; `--dry-run` only prints it |
| `copilot status <id> applied` | Record where it stands; `--note "..."` is kept in the history |
| `copilot today` | What to do next, most urgent first, and your weekly count |
| `copilot check [link]` | Time each step, to find out what is slow or failing |
| `copilot ui` | The tracker page, in your browser |
| `copilot serve` | The HTTP API on `127.0.0.1:8000`, documented at `/docs` |

Statuses: `saved`, `scored`, `kit_ready` and `drafted` are set for you. `applied`, `interviewing`,
`offer`, `rejected` and `closed` are yours to set.

## How it works

- **Adding** is one Gemini call that fills in a form. An email address or contact name that does
  not appear in the posting is dropped.
- **Scoring** is a CrewAI job analyst. It rates skills, experience and preferences; Python computes
  the total (50%, 30%, 20%). 70 or more means apply, 50 to 69 maybe, below 50 skip.
- **The kit** comes from two more agents, a resume strategist and an email writer. Every bullet
  must cite a line of your profile.
- **The fact checker** is plain Python. It looks for placeholders, numbers, years, skills,
  employers, links and names that your profile or the posting does not support. If it finds an
  error, the agents get one chance to fix it. A kit that still has errors cannot become a draft
  until you edit it or pass `--force`.

The checker compares words and numbers, not meaning. It will not notice a true number used in a
misleading sentence, so **read every kit before you use it**.

## Your data

`profile.yaml`, `copilot.db`, `.env` and the Google files stay in this folder and are in
`.gitignore`. Set `COPILOT_HOME` to keep them somewhere else.

Gemini receives the posting and your profile without your email address and phone number. On the
free tier, Google may use what you send to improve its products; the paid tier does not. If you
switch to Claude, its default model requires Anthropic's 30-day data retention. CrewAI's telemetry and
its own copy of task outputs are turned off. The API and the page have no login, so they listen on
this computer only.

## Settings

Set these in `.env` or the environment.

| Name | Meaning |
| --- | --- |
| `GEMINI_API_KEY` | Your Gemini key |
| `ANTHROPIC_API_KEY` | Your Claude key, only for `COPILOT_BRAIN=claude` |
| `COPILOT_MODEL` | Default `gemini-3.8-flash`, or `claude-opus-5-6` with the Claude brain |
| `COPILOT_BRAIN` | `gemini` (default), `claude`, or `demo` for the offline rules |
| `COPILOT_HOME` | Folder for your private files (default: the current one) |

When the chosen Gemini model is busy, the app says so and uses `gemini-3.5-flash-lite` for the next
10 minutes.

## Development

```bash
pytest          # offline; uses the demo brain and a fake Gmail
ruff check . && ruff format --check .
```

| File in `src/job_copilot/` | Role |
| --- | --- |
| `service.py` | Every action; `cli.py`, `api.py` and `dashboard.py` are thin layers over it |
| `intake.py` | Links and pasted text to clean postings; duplicates |
| `brain.py`, `prompts.py`, `demo.py` | Gemini and Claude, the prompts, and the offline stand-in |
| `crew.py` | The CrewAI agents |
| `checker.py`, `skills.py` | The fact checker |
| `check.py` | The timings behind `copilot check` |
| `gmail.py` | `drafts.create`, and nothing else |
| `store.py` | SQLite |

See [PLAN.md](PLAN.md) for the milestones and what is out of scope.

## Demo page

`demo/index.html` is a self-contained page with a made-up person and made-up jobs. Open it in any
browser. `python demo/build.py` rebuilds it by running the real app with the offline demo rules.

## Live version

`live/` is a small page that runs the real app with Gemini, with a daily limit. A job link fills in the
posting and a PDF resume fills in the profile.

```bash
uvicorn live.app:app      # then open http://localhost:8000
```

It is hosted at https://job-copilot-live.vercel.app on Vercel's free plan. To update it:

```bash
python live/build_vercel.py ../job-copilot-live    # an empty folder; copies only what is needed
cd ../job-copilot-live
npx vercel deploy --prod --project job-copilot-live
```

`GEMINI_API_KEY` is set in the Vercel project and never leaves it. A free key is enough:
the page is closed to visitors in the EEA, Switzerland and the UK, where
[Google's terms](https://ai.google.dev/gemini-api/terms) require a paid key, and where Gemini is not
available.

## Checker test

`evaluation/` holds 30 emails written by Gemini, the false claims marked in them, and the script that
scores the checker: `python evaluation/score_checker.py`.
