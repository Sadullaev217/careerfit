# Deployment

CareerFit runs as a free public demo for a portfolio, in one environment named **staging**. Every part
is on a free plan; no payment card is attached to any of them.

| Part                     | Where                                                             | How it deploys                                                                                  |
| ------------------------ | ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Web app                  | Vercel Hobby, project `careerfit-demo`                            | GitHub Actions builds and deploys it; Vercel's own Git deploys are off (`apps/web/vercel.json`) |
| API and its AI jobs      | Modal Starter ($30 of free credits a month), app `careerfit-demo` | GitHub Actions runs `modal deploy deploy/modal_app.py`                                          |
| AI model                 | Groq free plan, `openai/gpt-oss-120b` (`GROQ_MODEL`)              | Nothing to deploy                                                                               |
| Database, sign-in, files | Supabase free, the existing project (`lycbtrlbgouloozdcwuy`)      | Migrations run in GitHub Actions before each deploy                                             |
| Errors, analytics        | Sentry and PostHog free plans (optional)                          | Reports carry no personal data                                                                  |

Addresses: web `https://careerfit-demo.vercel.app`, API
`https://sadulloevshokhjakhon--careerfit-demo-api.us-east.modal.run`.

## How a change reaches the demo

1. A push to `main` runs CI (`ci.yml`): lint, types, unit and database tests, Playwright e2e, the Docker
   image, and the backup drill.
2. When CI passes, `deploy.yml` deploys that commit: migrations on the database; then the API on Modal,
   which builds the image from `apps/api/Dockerfile`; then the web app on Vercel; then a check that both
   answer.
3. To redeploy without a new commit: GitHub, Actions, **Deploy**, Run workflow, branch `main`.

Rolling back: run Deploy from an older commit. Vercel has Instant Rollback. Migrations don't roll back by
themselves; see [runbook.md](runbook.md#a-migration-broke-something).

## How the API runs on Modal

`deploy/modal_app.py` runs the API image as **one** container (`max_containers=1`):

- It starts on the first request (about 10 seconds) and stops after 5 minutes without any, so an idle
  demo spends no credits. The uptime check wakes it once an hour.
- There is no Redis or Celery worker. With `CELERY_TASK_ALWAYS_EAGER=true` each AI job runs in the same
  container right after the request that started it, and rate limits are counted in memory
  (`SINGLE_INSTANCE=true`), which is complete because there is one process.
- The jobs Celery beat runs on a full server are Modal cron functions: file and demo-account clean-up
  nightly at 03:30 UTC, the Job Bank refresh on Mondays at 06:00 UTC.
- ClamAV needs more memory than the demo has, so `MALWARE_SCANNER=off`, which the API allows only with
  `DEMO_MODE=true`. Uploads are still checked for type, size and structure, stay private, and are only
  parsed. The privacy policy says so.

## How the API is protected

Every request to the API on Modal, even a refused one, would start the container and spend credits. So
the API requires a Modal **proxy token** (`requires_proxy_auth=True` in `deploy/modal_app.py`): Modal
answers a request without it with a 401 before any container starts.

- The web app and the phone app don't call Modal. They call `https://careerfit-demo.vercel.app/api/*`,
  and the site (`apps/web/src/lib/api-proxy.ts`) checks the person's Supabase token. A valid one: the
  site passes the request on to Modal with the proxy token. No token or a bad one: the site answers 401
  itself and Modal never hears of it.
- The token lives in Vercel (`MODAL_PROXY_TOKEN_ID`, `MODAL_PROXY_TOKEN_SECRET`, server-only) and in
  GitHub's secrets of the same names, for the uptime and post-deploy checks, which call Modal directly.
- Vercel takes at most 4.5 MB in one request, so uploads are limited to 4 MB.
- What it doesn't stop: anyone can make a free account and send requests with its token. Rate limits per
  account still apply.

Its settings are the Modal secret **careerfit-demo** (modal.com, Secrets):

| Key                                                    | Value                                                    |
| ------------------------------------------------------ | -------------------------------------------------------- |
| `ENVIRONMENT`                                          | `staging`                                                |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY`                  | the project's address and secret key                     |
| `WEB_URL`                                              | `https://careerfit-demo.vercel.app`                      |
| `ALLOWED_ORIGINS`                                      | `["https://careerfit-demo.vercel.app"]`                  |
| `LLM_PROVIDER`, `GROQ_API_KEY`                         | in the separate secret **careerfit-demo-ai** (below)     |
| `OLLAMA_FALLBACK`                                      | `false` (there is no local model)                        |
| `CELERY_TASK_ALWAYS_EAGER`, `SINGLE_INSTANCE`          | `true`, `true`                                           |
| `RATE_LIMIT_STORAGE`, `MALWARE_SCANNER`                | `memory://`, `off`                                       |
| `DEMO_MODE`, `DEMO_DAILY_AI_JOBS`, `DEMO_ACCOUNT_DAYS` | `true`, `8`, `30`                                        |
| `DEMO_USER_DAILY_AI_JOBS`                              | `4`: one account's share of the day                      |
| `LLM_DAILY_BUDGET_USD`, `LLM_USER_DAILY_BUDGET_USD`    | `0`, `0` (the model is free; the budget check isn't run) |
| `SENTRY_DSN`, `POSTHOG_PROJECT_TOKEN`                  | optional                                                 |

To change one: `modal secret create careerfit-demo --force KEY=value ...` with **all** keys, or edit it
in the dashboard, then redeploy.

The AI settings are a second secret, **careerfit-demo-ai**, listed after the first so its values win:
`LLM_PROVIDER` = `groq`, `GROQ_API_KEY`, and `DEMO_DAILY_AI_JOBS` = `8`, which overrides the main secret's 15. A resume takes about 5,000 Groq tokens and an analysis about 31,000, and the free plan allows about
200,000 a day, so 8 jobs (about 4 resumes and 4 analyses) fit. To change it:
`modal secret create careerfit-demo-ai --force LLM_PROVIDER=groq GROQ_API_KEY=... DEMO_DAILY_AI_JOBS=8`,
then redeploy.

## Demo mode

The API's `DEMO_MODE` turns on the public demo's settings (`app/demo.py`), and the web and phone apps show
it when `NEXT_PUBLIC_DEMO_MODE` and `EXPO_PUBLIC_DEMO_MODE` are `true`:

- Every account gets Pro and every detailed report; payments are off and the apps hide them.
- Documents and onboarding offer a made-up **sample resume**, so visitors needn't upload their own.
- At most `DEMO_DAILY_AI_JOBS` (8) resumes read plus analyses a day, for everyone together, and
  `DEMO_USER_DAILY_AI_JOBS` (4) for one account; then "come back tomorrow". Deleting a document doesn't
  give its turn back, because finished AI jobs are also counted in `llm_usage`. Groq's free plan allows
  about 1,000 requests and 8,000 tokens a minute per model; a resume takes about 4,000 tokens.
- Accounts and everything in them are deleted `DEMO_ACCOUNT_DAYS` (30) days after sign-up, by the
  nightly job. The banner and the privacy policy say so.

## Limits of the free setup

- **Modal**: $30 of credits a month. One awake container costs about $0.05 an hour, so the demo can be
  awake about 20 days a month in all; usage shows at modal.com, Usage. Without a card, running out stops
  the API until the next month instead of charging.
- **Groq**: the free plan has per-minute and daily limits, and models can be retired. Uptime checks every
  hour that the model is still offered; how to switch is in docs/runbook.md, "The site is down".
- **Vercel Hobby**: non-commercial use only, which a portfolio demo is.
- **Supabase free** pauses a project after a week without requests; the hourly uptime check keeps it
  awake.
- **GitHub** turns off scheduled workflows in a public repository after 60 days without activity, so
  Uptime and the dependency audit stop until someone turns them back on (docs/runbook.md).
- **Signed-in people can wake the API.** Anonymous requests are refused before they reach Modal (see
  "How the API is protected"), but each request from an account starts the container for 5 minutes.
  Someone with a free account requesting it every few minutes, day and night, would spend the month's
  credits in about three weeks. Watch modal.com, Usage, and delete such an account in Supabase.

## Setting it up, once

Already done for the current demo; these are the steps to rebuild it.

1. **Supabase.** Settings, API keys: the publishable key and a secret key. Database, Settings: reset the
   database password and turn on **Enforce SSL**. Authentication, Sign In / Providers, Email: **Minimum
   password length** 8, as the apps require. Authentication, URL Configuration: Site URL
   `https://careerfit-demo.vercel.app`; Redirect URLs `https://careerfit-demo.vercel.app/auth/callback`,
   `careerfit://auth/callback`.
2. **Groq.** https://console.groq.com: Settings, Data Controls, turn on Global ZDR; then
   https://console.groq.com/keys: create a key.
3. **Modal.** Sign up at https://modal.com, then on your computer `uv tool install modal` and
   `modal token new`. Create the secret above, then `modal deploy deploy/modal_app.py`, which prints the
   API's address. Create the proxy token with `modal workspace proxy-tokens create --name
careerfit-demo-vercel`; it prints the ID and secret once.
4. **Vercel.** New project `careerfit-demo`, Root Directory `apps/web`, Next.js. Environment Variables
   for Production: `NEXT_PUBLIC_API_URL` = `/api`, `API_UPSTREAM_URL` (the Modal address),
   `MODAL_PROXY_TOKEN_ID` and `MODAL_PROXY_TOKEN_SECRET` (marked Sensitive), `NEXT_PUBLIC_SUPABASE_URL`,
   `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_ENVIRONMENT` = `staging`,
   `NEXT_PUBLIC_DEMO_MODE` = `true`, optionally `NEXT_PUBLIC_SENTRY_DSN` and
   `NEXT_PUBLIC_POSTHOG_TOKEN`. Account settings, Tokens: create a token for GitHub.
5. **GitHub.** Repository, Settings, Secrets and variables, Actions.

| Secret                        | Value                                                               |
| ----------------------------- | ------------------------------------------------------------------- |
| `MODAL_TOKEN_ID`              | from `~/.modal.toml`, or a new token at modal.com, Settings, Tokens |
| `MODAL_TOKEN_SECRET`          | the same token's secret                                             |
| `STAGING_SUPABASE_DB_URL`     | session pooler URI with the database password                       |
| `STAGING_SUPABASE_SECRET_KEY` | the Supabase secret key, for backups                                |
| `VERCEL_TOKEN`                | from step 4                                                         |
| `BACKUP_PASSPHRASE`           | a long random passphrase; keep it in your password manager too      |
| `MODAL_PROXY_TOKEN_ID`        | the proxy token from step 3, for the uptime and deploy checks       |
| `MODAL_PROXY_TOKEN_SECRET`    | the same token's secret                                             |

| Variable                             | Value                                      |
| ------------------------------------ | ------------------------------------------ |
| `STAGING_API_URL`                    | the Modal address                          |
| `STAGING_WEB_URL`                    | `https://careerfit-demo.vercel.app`        |
| `STAGING_SUPABASE_URL`               | `https://lycbtrlbgouloozdcwuy.supabase.co` |
| `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` | the Vercel team ID and the project's ID    |

Deploys stay skipped until `STAGING_API_URL` is set. Then your GitHub profile, Settings, Notifications,
Actions: **Send notifications for failed workflows only**, so uptime and backup failures email you.

6. **Phone app.** The `preview` build profile in `apps/mobile/eas.json` already carries the demo's public
   addresses (`EXPO_PUBLIC_API_URL`, which is the site's `/api`, `EXPO_PUBLIC_WEB_URL`, `EXPO_PUBLIC_SUPABASE_URL`,
   `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY`) and `EXPO_PUBLIC_DEMO_MODE` = `true`. They are public by
   design; update them there if an address changes.

   The APK built from this profile is on GitHub Releases as `careerfit-demo.apk`. To publish a new one, run
   `npx eas-cli@latest build -p android --profile preview` in `apps/mobile` and attach the APK to a new release
   with the same file name, so the README's link to the latest release keeps working.

## Alternative: a server with its own AI model

`deploy/compose.yml`, `deploy/setup-server.sh` and `scripts/server-deploy.sh` run the whole stack (API,
Celery, Redis, ClamAV and an Ollama model, so resumes never reach an AI company) on one VM with at least
12 GB of memory, such as an Oracle Cloud Always Free Arm VM when one is available. That path needs the
server's `.env` from `deploy/server.env.example` and a deploy job over SSH in place of the Modal one;
see this file's history before 24 November 2026 for the full steps.
