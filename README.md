# CareerFit

Upload a resume, pick a job and a Canadian province, and see how well you fit. You get a score out of
100 with a reason for every point, the pay you can expect, the gaps worth the most points, and a plan for
your first 30, 60 and 90 days.

**[Open the live demo](https://careerfit-demo.vercel.app)** ·
[See an example report without signing in](https://careerfit-demo.vercel.app/en/example) ·
[Download the Android app](https://github.com/Sadullaev217/careerfit/releases/latest/download/careerfit-demo.apk)

The demo is free. A made-up sample resume is built in, so you don't have to upload your own, and
accounts are deleted after 30 days. If nobody has used it for a while, the first request takes about 10
seconds while the server starts.

|                                                                    Landing page                                                                    |                                                                                     Result for the sample resume                                                                                      |
| :------------------------------------------------------------------------------------------------------------------------------------------------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: |
| ![Landing page with the headline "See where you stand for the job you want" and an example score broken down by category](docs/images/landing.png) | ![Result for the made-up sample resume: 69 out of 100 for software developers in Ontario, likely pay of $119,000 to $130,350, strengths, and the gaps worth the most points](docs/images/results.png) |

|                                                                  Action plan                                                                  |                                                                       Job market                                                                       |
| :-------------------------------------------------------------------------------------------------------------------------------------------: | :----------------------------------------------------------------------------------------------------------------------------------------------------: |
| ![Action plan with steps for the first 30, 60 and 90 days, then each suggested step with its priority, kind and effort](docs/images/plan.png) | ![Job market page for software developers in Ontario: 209 job ads, their typical pay, and the skills the job usually requires](docs/images/market.png) |

## What it does

- Reads a resume from a PDF or Word file, including scanned PDFs. The phone app can also scan paper
  pages with the camera.
- Scores the resume for an occupation and province on six parts: required skills, other useful skills,
  experience, education, portfolio and seniority. Each part says what it found and what it missed.
- Estimates yearly pay from real Job Bank ads for that job in that province.
- Ranks the gaps by how many points closing each one would add, suggests other jobs that fit, and turns
  the gaps into a 30, 60 and 90 day plan.
- Rewrites resume lines to bring out the skills a job needs, using only what the resume already says.
- Saves the result as a PDF, keeps a history so you can see your score change, and shows the job market
  for any occupation.
- Works on the web and on Android, in English and Russian.

## How the score works

The score is plain arithmetic in [`scoring.py`](apps/api/app/scoring.py), so the same reading of a resume
always gets the same score. AI does one narrow job: it decides which skills the resume shows, and it must
quote the line that proves each one. Code throws out any claim without a quote.

Before any AI sees a resume, the name, contact details and personal details such as age, gender or
nationality are removed. Two checks run the real model on made-up resumes: one changes the personal
details, the other hides instructions in the resume.

On 11 made-up resumes, the demo's model scores 98% against the answer key and the local one 96%. CI replays
those recorded answers on every push, so a prompt change fails until the check is run again. The
[reports](apps/api/eval/reports) list every miss. AI readings can still vary between runs, and the
[security checklist](docs/security-checklist.md#real-model-results) says by how much.

The skills come from ESCO, the EU's list of skills and occupations, and the job ads from Canada's
[Job Bank open data](https://open.canada.ca/data/en/dataset/ea639e28-c0fc-48bf-b5dd-b8899bd43072).

## Built with

| Part         | Tools                                                                  |
| ------------ | ---------------------------------------------------------------------- |
| Web          | Next.js 16, React 19, Tailwind CSS 4, shadcn/ui                        |
| Phone        | Expo SDK 58, Expo Router, React Native                                 |
| API          | Python 3.12, FastAPI, Celery                                           |
| Data         | Supabase: Postgres with row-level security, sign-in and file storage   |
| AI           | Ollama on your own computer, or Groq's free plan in the demo           |
| Shared code  | TypeScript types, the API client and Zod schemas used by web and phone |
| Tests and CI | pytest, Playwright, Maestro, GitHub Actions                            |

## How the demo runs

Everything runs on free plans with no payment card:

```text
Browser or phone app
  └─> Vercel (web app)       checks that you are signed in, then passes the request on
        └─> Modal (API)      refuses anything without the site's token, so strangers can't wake it
              ├─> Supabase   database, sign-in, files
              └─> Groq       free AI model
```

Each commit on `main` that passes CI is deployed by GitHub Actions. An hourly check makes sure the site
answers and the free AI model is still offered. Details, limits and costs are in
[docs/deployment.md](docs/deployment.md).

## Repository

| Path              | What it is                                         |
| ----------------- | -------------------------------------------------- |
| `apps/web`        | Next.js web app                                    |
| `apps/mobile`     | Expo phone app                                     |
| `apps/api`        | FastAPI backend, AI jobs and scoring               |
| `packages/shared` | Types, API client and schemas shared by both apps  |
| `supabase`        | Database migrations                                |
| `deploy`          | The Modal app and an alternative self-hosted setup |
| `docs`            | Guides, listed below                               |

## Run it yourself

You need Node 20+, pnpm, [uv](https://docs.astral.sh/uv/) and Docker.

```bash
pnpm install
pnpm services
pnpm dev
```

This starts the web app at `http://localhost:3000`, the API at `http://localhost:8000` and the phone
app's dev server, on your own computer only. Setting up Supabase, the AI model, the job data and the
phone app is covered in [docs/development.md](docs/development.md).

## Docs

- [development.md](docs/development.md): running it locally, and how scoring, AI and the job data work
- [deployment.md](docs/deployment.md): how the free demo is hosted and protected
- [runbook.md](docs/runbook.md): what to do when something breaks
- [security-checklist.md](docs/security-checklist.md): what is protected and how
- [testing.md](docs/testing.md): unit, database, end-to-end and phone tests
- [ai-providers.md](docs/ai-providers.md): local and hosted AI models
- [mobile-release-checklist.md](docs/mobile-release-checklist.md): getting the phone app into stores
- [payments.md](docs/payments.md): Stripe payments, which the demo turns off
