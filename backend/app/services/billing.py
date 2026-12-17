"""Billing-cycle math and merchant-name normalization."""
import re
from datetime import date, timedelta
from decimal import Decimal

MONTHLY_FACTOR = {
    "weekly": Decimal(52) / Decimal(12),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / Decimal(3),
    "yearly": Decimal(1) / Decimal(12),
}

_SUFFIXES = re.compile(
    r"\b(inc|llc|ltd|corp|co|company|team|support|billing|payments?|no-?reply|the)\b|\.(com|net|io|ai|co|app|tv|org)\b"
)


def normalize_merchant(name: str) -> str:
    """'Netflix, Inc.' / 'netflix.com' / 'The Netflix Team' -> 'netflix'."""
    key = name.lower()
    key = _SUFFIXES.sub(" ", key)
    key = re.sub(r"[^a-z0-9+]+", "", key)
    return key or name.lower().strip()


def monthly_cost(amount: Decimal | None, cycle: str) -> Decimal | None:
    if amount is None or cycle not in MONTHLY_FACTOR:
        return None
    return (Decimal(amount) * MONTHLY_FACTOR[cycle]).quantize(Decimal("0.01"))


def add_cycle(d: date, cycle: str) -> date | None:
    if cycle == "weekly":
        return d + timedelta(days=7)
    months = {"monthly": 1, "quarterly": 3, "yearly": 12}.get(cycle)
    if months is None:
        return None
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    # Clamp the day (Jan 31 + 1 month -> Feb 28/29).
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    return None


def project_next_charge(
    next_charge_date: date | None, last_charged_at: date | None, cycle: str, today: date
) -> date | None:
    """Best guess for the next charge on or after today."""
    anchor = next_charge_date or (add_cycle(last_charged_at, cycle) if last_charged_at else None)
    if anchor is None:
        return None
    # Roll a stale date forward (bounded, so bad data can't loop forever).
    for _ in range(600):
        if anchor >= today:
            return anchor
        nxt = add_cycle(anchor, cycle)
        if nxt is None:
            return None
        anchor = nxt
    return None
