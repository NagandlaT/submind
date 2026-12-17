import json
from datetime import date
from decimal import Decimal

import httpx

from app.services.demo_data import demo_emails
from app.services.detector import (
    OpenAIDetector, RuleBasedDetector, detect_cycle, find_date, looks_relevant, parse_amount,
)
from tests.helpers import make_email

rules = RuleBasedDetector()


def test_parse_amount_prefers_total():
    assert parse_amount("Item $3.00. Total: $15.49") == (Decimal("15.49"), "USD")
    assert parse_amount("Amount: EUR 1,299.00") == (Decimal("1299.00"), "EUR")
    assert parse_amount("£4.50 a month") == (Decimal("4.50"), "GBP")
    assert parse_amount("Price GBP 4.50") == (Decimal("4.50"), "GBP")
    assert parse_amount("no money here") == (None, "USD")


def test_find_date_formats():
    assert find_date("renews on December 24, 2026.") == date(2026, 12, 24)
    assert find_date("on 3 Jan 2027") == date(2027, 1, 3)
    assert find_date("date: 2027-02-01") == date(2027, 2, 1)
    assert find_date("on 02/14/2027") == date(2027, 2, 14)
    assert find_date("Foo 45, 2026") is None


def test_detect_cycle():
    assert detect_cycle("$9.99/mo") == "monthly"
    assert detect_cycle("billed annually") == "yearly"
    assert detect_cycle("$4 per week") == "weekly"
    assert detect_cycle("hello") == "unknown"


def test_charge_email():
    d = rules.analyze(make_email(
        "Your Netflix receipt",
        "Your Standard plan subscription: $17.99 per month. Amount charged: $17.99. "
        "Your next billing date is January 1, 2027."))
    assert d.merchant == "Netflix"
    assert d.kind == "charge"
    assert d.amount == Decimal("17.99")
    assert d.billing_cycle == "monthly"
    assert d.next_charge_date == date(2027, 1, 1)
    assert d.category == "Streaming"
    assert d.confidence >= 0.8


def test_trial_email():
    d = rules.analyze(make_email(
        "Your free trial of Notion Plus has started",
        "Your free trial ends on December 26, 2026. After that, your plan is $12.00 per month.",
        sender="Notion <team@makenotion.com>"))
    assert d.kind == "trial"
    assert d.trial_ends_at == date(2026, 12, 26)
    assert d.next_charge_date == date(2026, 12, 26)
    assert d.amount == Decimal("12.00")


def test_cancellation_email():
    d = rules.analyze(make_email(
        "Your subscription has been cancelled",
        "Your New York Times digital subscription has been cancelled.",
        sender="The New York Times <nytimes@e.newyorktimes.com>"))
    assert d.kind == "cancellation"


def test_generic_sender_uses_domain():
    d = rules.analyze(make_email("Receipt", "Your Pro plan subscription $8/month",
                                 sender="Billing <billing@notion.so>"))
    assert d.merchant == "Notion"


def test_one_off_receipts_and_shipping_are_ignored():
    assert rules.analyze(make_email("Your Etsy purchase receipt", "Total: $32.00. Handmade mug.",
                                    sender="Etsy <transaction@etsy.com>")) is None
    assert not looks_relevant(make_email("Your order has shipped", "Your subscription box is on its way"))
    assert rules.analyze(make_email("Markets rally", "News of the day. Unsubscribe anytime.")) is None


def test_demo_inbox_yields_expected_merchants():
    found = {d.merchant for e in demo_emails() if (d := rules.analyze(e))}
    assert found == {"Netflix", "Spotify", "Adobe", "Notion", "OpenAI", "The New York Times",
                     "Dropbox", "Duolingo"}


# ---------------------------------------------------------------- OpenAI detector

def _openai_handler(payload: dict, calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        assert request.headers["Authorization"] == "Bearer sk-test"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})
    return handler


def _detector(handler) -> OpenAIDetector:
    return OpenAIDetector("sk-test", "test-model", "https://api.example.com/v1",
                          httpx.Client(transport=httpx.MockTransport(handler)))


def test_openai_detector_parses_structured_output():
    calls = []
    payload = {"is_subscription": True, "merchant": "Netflix", "kind": "charge", "amount": 17.99,
               "currency": "usd", "billing_cycle": "monthly", "next_charge_date": "2027-01-01",
               "trial_ends_at": None, "category": "Streaming", "confidence": 0.97}
    d = _detector(_openai_handler(payload, calls)).analyze(make_email("Your Netflix receipt", "subscription $17.99"))
    assert d.amount == Decimal("17.99") and d.currency == "USD"
    assert d.next_charge_date == date(2027, 1, 1)
    assert d.confidence == 0.97
    body = calls[0]
    assert body["model"] == "test-model"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert "Your Netflix receipt" in body["messages"][1]["content"]


def test_openai_detector_respects_not_a_subscription():
    calls = []
    payload = {"is_subscription": False, "merchant": None, "kind": "charge", "amount": None, "currency": None,
               "billing_cycle": "unknown", "next_charge_date": None, "trial_ends_at": None,
               "category": None, "confidence": 0.9}
    assert _detector(_openai_handler(payload, calls)).analyze(make_email("Receipt", "billing info")) is None


def test_openai_detector_skips_irrelevant_email_without_calling_api():
    calls = []
    assert _detector(_openai_handler({}, calls)).analyze(make_email("Lunch?", "want to grab lunch")) is None
    assert calls == []


def test_openai_detector_falls_back_to_rules_on_error():
    d = _detector(lambda r: httpx.Response(500)).analyze(
        make_email("Your Netflix receipt", "Your subscription: $17.99 per month."))
    assert d is not None and d.merchant == "Netflix" and d.amount == Decimal("17.99")
