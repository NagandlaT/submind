from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Subscription, User
from app.schemas import (
    EventOut, Status, SubscriptionCreate, SubscriptionOut, SubscriptionUpdate, Summary,
)
from app.services.billing import monthly_cost, normalize_merchant
from app.services.subscriptions import next_charge_for, summarize

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])

_STATUS_ORDER = {"trial": 0, "active": 1, "cancelled": 2}


def _out(sub: Subscription, today: date) -> SubscriptionOut:
    out = SubscriptionOut.model_validate(sub)
    out.next_charge_date = next_charge_for(sub, today)
    out.monthly_cost = monthly_cost(sub.amount, sub.billing_cycle)
    return out


def _owned(db: Session, user: User, sub_id: int) -> Subscription:
    sub = db.get(Subscription, sub_id)
    if sub is None or sub.user_id != user.id:
        raise HTTPException(404, "Subscription not found")
    return sub


@router.get("", response_model=list[SubscriptionOut])
def list_subscriptions(
    status: Status | None = Query(default=None),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    q = select(Subscription).where(Subscription.user_id == user.id)
    if status:
        q = q.where(Subscription.status == status)
    subs = db.scalars(q).all()
    today = date.today()
    subs = sorted(subs, key=lambda s: (_STATUS_ORDER.get(s.status, 3), s.merchant.lower()))
    return [_out(s, today) for s in subs]


@router.get("/summary", response_model=Summary)
def subscription_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user.id)).all()
    return summarize(list(subs), date.today())


@router.post("", response_model=SubscriptionOut, status_code=201)
def create_subscription(body: SubscriptionCreate, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    sub = Subscription(
        user_id=user.id, merchant_key=normalize_merchant(body.merchant), source="manual",
        user_edited=True, confidence=1.0, **body.model_dump() | {"currency": body.currency.upper()},
    )
    db.add(sub)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"You already track {body.merchant}.")
    return _out(sub, date.today())


@router.patch("/{sub_id}", response_model=SubscriptionOut)
def update_subscription(sub_id: int, body: SubscriptionUpdate, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    sub = _owned(db, user, sub_id)
    changes = body.model_dump(exclude_unset=True)
    if "currency" in changes and changes["currency"]:
        changes["currency"] = changes["currency"].upper()
    for field, value in changes.items():
        setattr(sub, field, value)
    if "merchant" in changes:
        sub.merchant_key = normalize_merchant(sub.merchant)
    sub.user_edited = True
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another subscription already has that name.")
    return _out(sub, date.today())


@router.delete("/{sub_id}", status_code=204)
def delete_subscription(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, user, sub_id))
    db.commit()


@router.get("/{sub_id}/events", response_model=list[EventOut])
def subscription_events(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned(db, user, sub_id).events
