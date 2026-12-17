"""Runs one inbox scan: fetch emails -> prefilter -> detect -> merge into subscriptions."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models import ProcessedMessage, ScanRun, User
from app.services import google
from app.services.demo_data import demo_emails
from app.services.detector import Detector, OpenAIDetector, RuleBasedDetector, looks_relevant
from app.services.email_parser import EmailMessage, parse_gmail_message
from app.services.http import make_http_client
from app.services.subscriptions import apply_detection

log = logging.getLogger(__name__)


class ScanError(Exception):
    pass


def build_detector(http: httpx.Client) -> Detector:
    if settings.ai_enabled:
        return OpenAIDetector(settings.OPENAI_API_KEY, settings.OPENAI_MODEL, settings.OPENAI_BASE_URL, http)
    return RuleBasedDetector()


def gmail_query_for(user: User) -> str:
    if user.last_scan_at:
        # Incremental scan: only mail since the last scan (with a day of overlap).
        since = (user.last_scan_at - timedelta(days=1)).strftime("%Y/%m/%d")
        return f"{google.GMAIL_QUERY} after:{since}"
    return f"{google.GMAIL_QUERY} newer_than:{settings.GMAIL_SCAN_DAYS}d"


def fetch_gmail_emails(user: User, http: httpx.Client, skip_ids: set[str]) -> list[EmailMessage]:
    if not user.encrypted_refresh_token:
        raise ScanError("Gmail is not connected. Sign in with Google to grant read-only Gmail access.")
    refresh_token = decrypt_secret(user.encrypted_refresh_token)
    if not refresh_token:
        raise ScanError("Stored Google credentials can't be read (was SECRET_KEY changed?). Sign in again.")
    try:
        access_token = google.refresh_access_token(refresh_token, http)
    except google.GoogleAuthError as exc:
        raise ScanError(str(exc)) from exc
    gmail = google.GmailClient(access_token, http)
    ids = gmail.list_message_ids(gmail_query_for(user), settings.GMAIL_MAX_MESSAGES)
    return [parse_gmail_message(gmail.get_message(i)) for i in ids if i not in skip_ids]


def run_scan(db: Session, scan: ScanRun, http: httpx.Client, detector: Detector | None = None) -> ScanRun:
    user = db.get(User, scan.user_id)
    detector = detector or build_detector(http)
    scan.detector = detector.name
    try:
        seen = set(db.scalars(
            select(ProcessedMessage.gmail_message_id).where(ProcessedMessage.user_id == user.id)))
        if scan.source == "demo":
            emails = [e for e in demo_emails() if e.id not in seen]
        else:
            emails = fetch_gmail_emails(user, http, seen)

        scan.emails_scanned = len(emails)
        # Oldest first, so the newest email ends up defining the current state.
        for email in sorted(emails, key=lambda e: e.date):
            db.add(ProcessedMessage(user_id=user.id, gmail_message_id=email.id))
            if not looks_relevant(email):
                continue
            scan.candidates += 1
            detection = detector.analyze(email)
            if detection is None:
                continue
            scan.detections += 1
            _, created = apply_detection(db, user, email, detection, source=detector.name)
            scan.new_subscriptions += int(created)

        user.last_scan_at = datetime.now(timezone.utc)
        scan.status = "succeeded"
    except (ScanError, httpx.HTTPError) as exc:
        db.rollback()
        scan.status = "failed"
        scan.error = str(exc) if isinstance(exc, ScanError) else f"Gmail request failed: {exc}"
        log.warning("scan %s failed: %s", scan.id, scan.error)
    scan.finished_at = datetime.now(timezone.utc)
    db.commit()
    return scan


def execute_scan_in_background(scan_id: int, session_factory: Callable[[], Session]) -> None:
    """Entry point for FastAPI BackgroundTasks: owns its own DB session and HTTP client."""
    db = session_factory()
    try:
        scan = db.get(ScanRun, scan_id)
        with make_http_client() as http:
            run_scan(db, scan, http)
    except Exception:  # never leave a scan stuck in "running"
        log.exception("scan %s crashed", scan_id)
        db.rollback()
        scan = db.get(ScanRun, scan_id)
        if scan:
            scan.status, scan.error = "failed", "Unexpected error during scan."
            scan.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
