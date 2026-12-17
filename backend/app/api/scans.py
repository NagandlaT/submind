from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db import session as db_session
from app.db.session import get_db
from app.models import ScanRun, User
from app.schemas import ScanOut
from app.services.scanner import execute_scan_in_background

router = APIRouter(prefix="/api/scans", tags=["scans"])


@router.post("", response_model=ScanOut, status_code=202)
def start_scan(background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    running = db.scalar(select(ScanRun).where(ScanRun.user_id == user.id, ScanRun.status == "running"))
    if running:
        raise HTTPException(409, "A scan is already running.")
    if not user.is_demo and not user.gmail_connected:
        raise HTTPException(400, "Gmail is not connected. Sign in with Google first.")
    scan = ScanRun(
        user_id=user.id, status="running", source="demo" if user.is_demo else "gmail",
        detector="ai" if settings.ai_enabled else "rules",
    )
    db.add(scan)
    db.commit()
    background.add_task(execute_scan_in_background, scan.id, db_session.SessionLocal)
    return scan


@router.get("", response_model=list[ScanOut])
def list_scans(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(ScanRun).where(ScanRun.user_id == user.id).order_by(ScanRun.id.desc()).limit(20)
    ).all()


@router.get("/latest", response_model=ScanOut | None)
def latest_scan(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalar(select(ScanRun).where(ScanRun.user_id == user.id).order_by(ScanRun.id.desc()).limit(1))
