from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import auth, scans, subscriptions
from app.core.config import settings
from app.db.session import get_db

app = FastAPI(
    title="SubMind API",
    description="AI-powered subscription discovery and management",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(auth.me_router)
app.include_router(subscriptions.router)
app.include_router(scans.router)


@app.get("/")
def root():
    return {"app": "SubMind API", "version": app.version, "env": settings.APP_ENV}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    """Verifies the DB connection is alive."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "db": "connected"}
