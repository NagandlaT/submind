# SubMind Backend

FastAPI + SQLAlchemy + PostgreSQL.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Run

```bash
# Make sure Postgres is up first (from project root):
#   docker compose up -d

uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs for interactive API docs.
