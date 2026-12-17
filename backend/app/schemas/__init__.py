from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Cycle = Literal["weekly", "monthly", "quarterly", "yearly", "unknown"]
Status = Literal["active", "trial", "cancelled"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(ORM):
    id: int
    email: str
    name: str | None
    picture_url: str | None
    is_demo: bool
    gmail_connected: bool
    last_scan_at: datetime | None


class AuthConfig(BaseModel):
    google_enabled: bool
    demo_enabled: bool
    ai_enabled: bool


class SubscriptionOut(ORM):
    id: int
    merchant: str
    amount: Decimal | None
    currency: str
    billing_cycle: Cycle
    status: Status
    category: str | None
    next_charge_date: date | None
    trial_ends_at: date | None
    last_charged_at: date | None
    monthly_cost: Decimal | None = None
    confidence: float
    source: str
    user_edited: bool


class SubscriptionCreate(BaseModel):
    merchant: str = Field(min_length=1, max_length=200)
    amount: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    billing_cycle: Cycle = "monthly"
    status: Status = "active"
    category: str | None = Field(default=None, max_length=64)
    next_charge_date: date | None = None
    trial_ends_at: date | None = None


class SubscriptionUpdate(BaseModel):
    merchant: str | None = Field(default=None, min_length=1, max_length=200)
    amount: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    billing_cycle: Cycle | None = None
    status: Status | None = None
    category: str | None = Field(default=None, max_length=64)
    next_charge_date: date | None = None
    trial_ends_at: date | None = None


class EventOut(ORM):
    id: int
    kind: str
    email_date: datetime
    subject: str
    sender: str
    amount: Decimal | None
    currency: str | None


class UpcomingCharge(BaseModel):
    subscription_id: int
    merchant: str
    date: date
    amount: Decimal | None
    currency: str
    is_trial_end: bool


class Summary(BaseModel):
    active_count: int
    trial_count: int
    cancelled_count: int
    unpriced_count: int
    monthly_total: dict[str, Decimal]
    yearly_total: dict[str, Decimal]
    monthly_by_category_usd: dict[str, Decimal]
    upcoming: list[UpcomingCharge]


class ScanOut(ORM):
    id: int
    status: str
    detector: str
    source: str
    emails_scanned: int
    candidates: int
    detections: int
    new_subscriptions: int
    error: str | None
    started_at: datetime
    finished_at: datetime | None
