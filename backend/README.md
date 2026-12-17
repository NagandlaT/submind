# SubMind Backend

FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL. See the [root README](../README.md) for the overview.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
alembic upgrade head
```

## Run

```bash
# Postgres must be up first (from project root): docker compose up -d
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs for interactive API docs.

## Test

```bash
pytest                                    # SQLite
TEST_DATABASE_URL=postgresql://... pytest # Postgres
```

## Layout

```
app/
  api/        routers: auth, subscriptions, scans; deps (current user)
  core/       settings, JWT + token encryption
  db/         engine, session, Base
  models/     User, Subscription, SubscriptionEvent, ScanRun, ProcessedMessage
  schemas/    Pydantic request/response models
  services/   google (OAuth + Gmail), email_parser, detector, billing, subscriptions, scanner, demo_data
migrations/   Alembic
tests/
```
