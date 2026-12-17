# First run

This walks through running SubMind locally from a fresh clone.

## 1. Start Postgres

```bash
docker compose up -d          # postgres:16 on localhost:5432 (user/db: submind)
```

## 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Edit `backend/.env`:

- `SECRET_KEY`: any long random string (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
  It signs sessions and encrypts stored Google tokens, so changing it signs everyone out and requires them
  to sign in with Google again before the next scan.
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`: optional, see [GOOGLE_OAUTH.md](GOOGLE_OAUTH.md).
- `OPENAI_API_KEY`: optional. Without it, the rule-based detector is used.

Create the tables and start the API:

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Check http://localhost:8000/health/db returns `{"status": "ok", "db": "connected"}` and browse the API at
http://localhost:8000/docs.

## 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The Next.js server proxies `/api/*` to the backend (`API_URL`, default
`http://localhost:8000`, see `frontend/.env.example`), so the browser only talks to one origin.

## 4. Try it

- **Demo:** click *Try the demo inbox*, then *Scan my inbox*. The demo inbox has 12 emails: 9 about
  8 subscriptions (including a price increase, a free trial, a cancellation and a renewal notice) and 3 that
  should be ignored (a shipping notice, a newsletter, a one-off receipt).
- **Your Gmail:** with Google credentials configured, click *Continue with Google*, approve read-only Gmail
  access, then scan. The first scan looks back `GMAIL_SCAN_DAYS` (365) days, up to `GMAIL_MAX_MESSAGES` (300)
  matching emails; later scans only fetch newer mail.

## Changing the schema

Edit the models in `backend/app/models/`, then:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

CI runs `alembic check` to fail if models and migrations drift apart.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Landing page says it can't reach the API | Start the backend on port 8000, or set `API_URL` for the frontend |
| "Google sign-in not configured" | Set both Google variables in `backend/.env` and restart the backend |
| Google says `redirect_uri_mismatch` | The redirect URI in Google Cloud must exactly equal `GOOGLE_REDIRECT_URI` |
| Scan fails with "sign in again" | The Google refresh token was revoked or `SECRET_KEY` changed: sign in with Google again |
| No refresh token after sign-in | Remove SubMind from https://myaccount.google.com/permissions and sign in again |
