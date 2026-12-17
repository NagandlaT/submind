from datetime import date
from decimal import Decimal

from app.services.billing import add_cycle, monthly_cost, normalize_merchant, project_next_charge


def test_normalize_merchant_merges_variants():
    assert normalize_merchant("Netflix, Inc.") == "netflix"
    assert normalize_merchant("netflix.com") == "netflix"
    assert normalize_merchant("The Netflix Team") == "netflix"
    assert normalize_merchant("Disney+") == "disney+"


def test_monthly_cost():
    assert monthly_cost(Decimal("120"), "yearly") == Decimal("10.00")
    assert monthly_cost(Decimal("10"), "weekly") == Decimal("43.33")
    assert monthly_cost(Decimal("30"), "quarterly") == Decimal("10.00")
    assert monthly_cost(Decimal("9.99"), "monthly") == Decimal("9.99")
    assert monthly_cost(Decimal("9.99"), "unknown") is None
    assert monthly_cost(None, "monthly") is None


def test_add_cycle_clamps_month_end():
    assert add_cycle(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert add_cycle(date(2026, 11, 15), "quarterly") == date(2027, 2, 15)
    assert add_cycle(date(2024, 2, 29), "yearly") == date(2025, 2, 28)
    assert add_cycle(date(2026, 1, 1), "unknown") is None


def test_project_next_charge_rolls_forward():
    today = date(2026, 12, 17)
    assert project_next_charge(None, date(2026, 10, 5), "monthly", today) == date(2027, 1, 5)
    assert project_next_charge(date(2026, 12, 20), None, "monthly", today) == date(2026, 12, 20)
    assert project_next_charge(None, date(2026, 10, 5), "unknown", today) is None
    assert project_next_charge(None, None, "monthly", today) is None
