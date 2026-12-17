# SubMind

**AI-powered subscription discovery.** SubMind connects to your Gmail (read-only), finds the receipts,
renewal notices and free-trial emails hiding in your inbox, and turns them into one dashboard: what you pay
per month and per year, what renews in the next 30 days, and which free trials are about to convert to paid.

![SubMind dashboard](docs/screenshots/dashboard.png)

## What it does

- **Sign in with Google.** OAuth 2.0 authorization-code flow with CSRF state, requesting only `gmail.readonly`.
  The Google refresh token is encrypted at rest (Fernet) so scans can run later without re-consent.
- **Scan Gmail.** A Gmail search narrows the inbox to billing-looking mail; each message is parsed
  (multipart, base64url, HTML to text). Scans are incremental and never analyze the same email twice.
- **Detect subscriptions with AI.** A cheap keyword prefilter drops irrelevant mail, then an OpenAI model
  extracts merchant, price, currency, billing cycle, next charge date, trial end and category using
  **strict JSON-schema structured output**. With no API key (or if a call fails) a rule-based detector takes over,
  so the app always works.
- **Merge evidence into subscriptions.** Emails from the same service (`Netflix, Inc.`, `netflix.com`...)
  merge into one subscription; the newest email defines the current price and status (charge, trial,
  renewal notice, cancellation). Every email is kept as "evidence" you can inspect.
- **Dashboard.** Monthly / yearly totals (cycle-normalized, per currency), upcoming charges with projected
  next-charge dates, spend by category, filters, manual add / edit / stop tracking. Your edits are never
  overwritten by later scans.
- **Demo mode.** "Try the demo inbox" runs the full pipeline on a built-in sample inbox, no Google account needed.
- **Privacy controls.** Read-only scope, per-user data isolation, and one-click account deletion that removes
  everything derived from your inbox.

| Landing | Evidence panel |
| --- | --- |
| ![Landing page](docs/screenshots/landing.png) | ![Subscription detail with source emails](docs/screenshots/detail.png) |

## Architecture

```
Next.js (App Router, React 19, Tailwind)          FastAPI
  /            landing, Google / demo sign-in       /api/auth/*        OAuth + session cookie (JWT)
  /dashboard   stats, table, upcoming, evidence     /api/scans         start scan (background task), poll
        |  /api/* proxied by Next rewrites  -->     /api/subscriptions list, summary, CRUD, evidence
                                                           |
                       scanner: Gmail API -> parse -> prefilter -> detector (OpenAI | rules) -> merge
                                                           |
                                                   PostgreSQL (SQLAlchemy 2 + Alembic)
                       users · subscriptions · subscription_events · scan_runs · processed_messages
```

| Layer | Tech |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, httpx |
| Database | PostgreSQL 16 (Docker) |
| Auth | Google OAuth 2.0 + JWT in an httpOnly cookie |
| AI | OpenAI Chat Completions with JSON-schema structured output (model configurable) |
| Email | Gmail API (`gmail.readonly`) |
| CI | GitHub Actions: pytest on SQLite and Postgres, migration drift check, lint, type-check, build |

Key code:

- `backend/app/services/detector.py`: prefilter, rule-based detector, OpenAI detector
- `backend/app/services/subscriptions.py`: merging detections, summary math
- `backend/app/services/scanner.py`: one scan, end to end
- `backend/app/services/google.py`: OAuth and the Gmail client
- `frontend/src/app/dashboard/page.tsx`: the dashboard

## Quick start

Prerequisites: Docker, Python 3.11+, Node 20+.

```bash
# 1. Database
docker compose up -d

# 2. Backend (http://localhost:8000, API docs at /docs)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # set SECRET_KEY; Google/OpenAI keys are optional
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (http://localhost:3000)
cd ../frontend
npm install
npm run dev
```

Open http://localhost:3000 and click **Try the demo inbox**, then **Scan my inbox**.

To scan your real Gmail, create Google OAuth credentials ([docs/GOOGLE_OAUTH.md](docs/GOOGLE_OAUTH.md)) and
put them in `backend/.env`. To use AI detection, add `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`).
More detail in [docs/PHASE_1.md](docs/PHASE_1.md).

## Tests

```bash
cd backend && pytest            # 39 tests, SQLite by default
TEST_DATABASE_URL=postgresql://submind:submind_dev_password@localhost:5432/submind_test pytest

cd frontend && npm run lint && npx tsc --noEmit && npm run build
```

The tests cover email parsing, amount / date / billing-cycle extraction, both detectors (the OpenAI call is
mocked, including its failure fallback), the full Google OAuth flow and a Gmail scan against a mocked Google,
merging and summary math, user edits surviving rescans, cross-user isolation and account deletion.

## API

| Method | Path | |
| --- | --- | --- |
| GET | `/api/auth/config` | which sign-in options and detector are enabled |
| GET | `/api/auth/google/login` | redirect to Google consent |
| GET | `/api/auth/google/callback` | OAuth callback, sets session cookie |
| POST | `/api/auth/demo` | sign in to the demo inbox |
| POST | `/api/auth/logout` | clear session |
| GET / DELETE | `/api/me` | current user / delete account and data |
| POST | `/api/scans` | start a scan (202, runs in background) |
| GET | `/api/scans`, `/api/scans/latest` | scan history / status |
| GET / POST | `/api/subscriptions` | list (filter `?status=`) / add manually |
| GET | `/api/subscriptions/summary` | totals, upcoming charges, spend by category |
| PATCH / DELETE | `/api/subscriptions/{id}` | edit / stop tracking |
| GET | `/api/subscriptions/{id}/events` | the emails behind a subscription |

## Roadmap

- Scheduled background rescans and email / push reminders before trials convert
- Gmail push notifications (Pub/Sub) instead of polling
- One-click cancel links and price-increase alerts
- Currency conversion for mixed-currency totals
