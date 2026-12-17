"""Merges per-email detections into one Subscription row per merchant, and computes summaries."""
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Subscription, SubscriptionEvent, User
from app.services.billing import add_cycle, monthly_cost, normalize_merchant, project_next_charge
from app.services.detector import Detection
from app.services.email_parser import EmailMessage


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def apply_detection(
    db: Session, user: User, email: EmailMessage, detection: Detection, source: str
) -> tuple[Subscription, bool]:
    """Records the email as an event and updates (or creates) the merchant's subscription.

    Returns (subscription, created). Emails may arrive in any order: only an email at least as
    new as the last one seen changes the subscription's current state (price, status, dates).
    """
    key = normalize_merchant(detection.merchant)
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id, Subscription.merchant_key == key))
    created = sub is None
    if created:
        sub = Subscription(
            user_id=user.id, merchant=detection.merchant, merchant_key=key, source=source,
            billing_cycle="unknown", status="active", currency=detection.currency,
            confidence=detection.confidence,
        )
        db.add(sub)

    is_latest = sub.last_email_at is None or email.date >= _aware(sub.last_email_at)
    if is_latest:
        sub.last_email_at = email.date
        if not sub.user_edited:
            _update_state(sub, detection)
        elif detection.next_charge_date:
            sub.next_charge_date = detection.next_charge_date
    # Fill blanks from older emails too.
    if sub.amount is None and detection.amount is not None and not sub.user_edited:
        sub.amount, sub.currency = detection.amount, detection.currency
    if sub.billing_cycle == "unknown" and detection.billing_cycle != "unknown" and not sub.user_edited:
        sub.billing_cycle = detection.billing_cycle
    if not sub.category and detection.category:
        sub.category = detection.category
    if detection.kind == "charge":
        charged = email.date.date()
        if sub.last_charged_at is None or charged > sub.last_charged_at:
            sub.last_charged_at = charged
    sub.confidence = max(sub.confidence or 0, detection.confidence)

    db.flush()
    db.add(SubscriptionEvent(
        user_id=user.id, subscription_id=sub.id, gmail_message_id=email.id, kind=detection.kind,
        email_date=email.date, subject=email.subject[:500], sender=email.sender[:320],
        amount=detection.amount, currency=detection.currency,
    ))
    return sub, created


def _update_state(sub: Subscription, d: Detection) -> None:
    if d.amount is not None and d.kind != "cancellation":
        sub.amount, sub.currency = d.amount, d.currency
    if d.billing_cycle != "unknown":
        sub.billing_cycle = d.billing_cycle

    if d.kind == "cancellation":
        sub.status = "cancelled"
        sub.next_charge_date = None
    elif d.kind == "trial":
        sub.status = "trial"
        sub.trial_ends_at = d.trial_ends_at or sub.trial_ends_at
        sub.next_charge_date = d.next_charge_date or d.trial_ends_at or sub.next_charge_date
    else:
        sub.status = "active"
        if d.next_charge_date:
            sub.next_charge_date = d.next_charge_date
        elif d.kind == "charge":
            sub.next_charge_date = None  # will be projected from last_charged_at


def next_charge_for(sub: Subscription, today: date) -> date | None:
    if sub.status == "cancelled":
        return None
    if sub.status == "trial" and sub.trial_ends_at and sub.trial_ends_at >= today:
        return sub.next_charge_date or sub.trial_ends_at
    return project_next_charge(sub.next_charge_date, sub.last_charged_at, sub.billing_cycle, today)


def summarize(subs: list[Subscription], today: date, horizon_days: int = 30) -> dict:
    monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    upcoming = []
    unpriced = 0
    active = trials = cancelled = 0
    horizon = date.fromordinal(today.toordinal() + horizon_days)

    for sub in subs:
        if sub.status == "cancelled":
            cancelled += 1
            continue
        if sub.status == "trial":
            trials += 1
        else:
            active += 1
        cost = monthly_cost(sub.amount, sub.billing_cycle) if sub.status == "active" else None
        if cost is None and sub.status == "active":
            unpriced += 1
        if cost is not None:
            monthly[sub.currency] += cost
            if sub.currency == "USD":
                by_category[sub.category or "Other"] += cost
        nxt = next_charge_for(sub, today)
        if nxt and nxt <= horizon:
            upcoming.append({
                "subscription_id": sub.id, "merchant": sub.merchant, "date": nxt,
                "amount": sub.amount, "currency": sub.currency, "is_trial_end": sub.status == "trial",
            })

    upcoming.sort(key=lambda u: u["date"])
    return {
        "active_count": active,
        "trial_count": trials,
        "cancelled_count": cancelled,
        "unpriced_count": unpriced,
        "monthly_total": {c: v.quantize(Decimal("0.01")) for c, v in monthly.items()},
        "yearly_total": {c: (v * 12).quantize(Decimal("0.01")) for c, v in monthly.items()},
        "monthly_by_category_usd": {k: v.quantize(Decimal("0.01")) for k, v in
                                    sorted(by_category.items(), key=lambda kv: -kv[1])},
        "upcoming": upcoming,
    }


__all__ = ["apply_detection", "summarize", "next_charge_for", "add_cycle"]
