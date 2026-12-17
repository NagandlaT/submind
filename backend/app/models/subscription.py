from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user import utcnow

BILLING_CYCLES = ("weekly", "monthly", "quarterly", "yearly", "unknown")
STATUSES = ("active", "trial", "cancelled")


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("user_id", "merchant_key", name="uq_subscription_user_merchant"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    merchant: Mapped[str] = mapped_column(String(200))
    # Normalized merchant name used to merge emails from the same service.
    merchant_key: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    billing_cycle: Mapped[str] = mapped_column(String(16), default="unknown")
    status: Mapped[str] = mapped_column(String(16), default="active")
    category: Mapped[str | None] = mapped_column(String(64))
    next_charge_date: Mapped[date | None] = mapped_column(Date)
    trial_ends_at: Mapped[date | None] = mapped_column(Date)
    last_charged_at: Mapped[date | None] = mapped_column(Date)
    last_email_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # ai | rules | manual
    # Once the user edits a subscription, scans stop overwriting their values.
    user_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="subscriptions")
    events = relationship(
        "SubscriptionEvent", back_populates="subscription", cascade="all, delete-orphan",
        order_by="SubscriptionEvent.email_date.desc()",
    )


class SubscriptionEvent(Base):
    """One email that was evidence for a subscription (a charge, a trial start, a cancellation...)."""

    __tablename__ = "subscription_events"
    __table_args__ = (UniqueConstraint("user_id", "gmail_message_id", name="uq_event_user_message"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subscription_id: Mapped[int] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True
    )
    gmail_message_id: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(32))  # charge | trial | renewal_notice | cancellation | signup
    email_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    subject: Mapped[str] = mapped_column(String(500))
    sender: Mapped[str] = mapped_column(String(320))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str | None] = mapped_column(String(3))

    subscription = relationship("Subscription", back_populates="events")
