"""Subscription detection.

Two detectors share one interface:
- RuleBasedDetector: regex/keyword heuristics. Free, offline, used when no OpenAI key is set
  and as a fallback when the AI call fails.
- OpenAIDetector: asks an OpenAI model to extract structured data (JSON schema output).

Both first run `looks_relevant`, a cheap prefilter, so only likely billing emails are analyzed.
"""
import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Protocol

import httpx

from app.services.email_parser import EmailMessage

log = logging.getLogger(__name__)

KINDS = ("charge", "trial", "renewal_notice", "cancellation", "signup")
CYCLES = ("weekly", "monthly", "quarterly", "yearly", "unknown")
CATEGORIES = (
    "Streaming", "Music", "Software", "Cloud Storage", "News", "Fitness", "Food",
    "Shopping", "Gaming", "Education", "Productivity", "AI", "Other",
)


@dataclass
class Detection:
    merchant: str
    kind: str = "charge"
    amount: Decimal | None = None
    currency: str = "USD"
    billing_cycle: str = "unknown"
    next_charge_date: date | None = None
    trial_ends_at: date | None = None
    category: str | None = None
    confidence: float = 0.5


class Detector(Protocol):
    name: str

    def analyze(self, email: EmailMessage) -> Detection | None: ...


# ---------------------------------------------------------------- prefilter

_RELEVANT = re.compile(
    r"subscription|renew|trial|membership|billing|receipt|invoice|your plan|"
    r"payment (?:received|confirmation|successful)|charged|auto-?pay|recurring|"
    r"premium|cancel(?:l)?ed|cancellation",
    re.IGNORECASE,
)
_SUBSCRIPTION_SIGNAL = re.compile(
    r"subscription|subscribed|membership|renew|free trial|trial (?:ends|period|expires)|"
    r"your (?:\w+ )?plan|per (?:month|year|week)|/\s?(?:mo|month|yr|year)\b|monthly|annual|yearly|"
    r"billing (?:period|cycle)|next (?:billing|payment|charge)|recurring|auto-?renew",
    re.IGNORECASE,
)
_NOISE = re.compile(r"order (?:has )?shipped|out for delivery|your order #|track your package", re.IGNORECASE)


def looks_relevant(email: EmailMessage) -> bool:
    text = f"{email.subject} {email.body[:2000]}"
    return bool(_RELEVANT.search(text)) and not _NOISE.search(email.subject)


# ---------------------------------------------------------------- shared helpers

_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY"}
_AMOUNT_RE = re.compile(
    r"(?P<sym>[$€£₹¥])\s?(?P<num>\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)"
    r"|(?P<code>USD|EUR|GBP|INR|CAD|AUD)\s?(?P<num2>\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)",
)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE_PATTERNS = [
    # December 24, 2026 / Dec 24 2026
    (re.compile(r"\b([A-Za-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})\b"), ("mon", "day", "year")),
    # 24 December 2026
    (re.compile(r"\b(\d{1,2}) ([A-Za-z]{3,9}),? (\d{4})\b"), ("day", "mon", "year")),
    # 2026-12-24
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), ("year", "month", "day")),
    # 12/24/2026
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), ("month", "day", "year")),
]


def parse_amount(text: str) -> tuple[Decimal | None, str]:
    """Returns the most prominent amount: the first one that follows a 'total'-ish word, else the first."""
    matches = list(_AMOUNT_RE.finditer(text))
    if not matches:
        return None, "USD"
    preferred = next(
        (m for m in matches
         if re.search(r"(total|amount|charged|price|billed|pay)\W{0,20}$", text[max(0, m.start() - 40):m.start()],
                      re.IGNORECASE)),
        matches[0],
    )
    num = preferred.group("num") or preferred.group("num2")
    currency = _CURRENCY_SYMBOLS.get(preferred.group("sym") or "", preferred.group("code") or "USD")
    try:
        return Decimal(num.replace(",", "")), currency
    except InvalidOperation:
        return None, currency


def _to_date(parts: dict) -> date | None:
    try:
        month = parts.get("month")
        if month is None:
            month = _MONTHS.get(parts["mon"][:3].lower())
            if month is None:
                return None
        return date(int(parts["year"]), int(month), int(parts["day"]))
    except (ValueError, KeyError):
        return None


def find_date(text: str) -> date | None:
    best: tuple[int, date] | None = None
    for regex, names in _DATE_PATTERNS:
        for m in regex.finditer(text):
            d = _to_date(dict(zip(names, m.groups())))
            if d and (best is None or m.start() < best[0]):
                best = (m.start(), d)
    return best[1] if best else None


def find_date_after(text: str, keywords: str) -> date | None:
    """Finds a date within ~60 chars after any of the keywords (e.g. 'renews on')."""
    for m in re.finditer(keywords, text, re.IGNORECASE):
        d = find_date(text[m.end():m.end() + 60])
        if d:
            return d
    return None


def detect_cycle(text: str) -> str:
    t = text.lower()
    if re.search(r"per year|/\s?(?:yr|year)\b|annual|yearly|12 months", t):
        return "yearly"
    if re.search(r"per quarter|quarterly|every 3 months", t):
        return "quarterly"
    if re.search(r"per week|weekly|/\s?(?:wk|week)\b", t):
        return "weekly"
    if re.search(r"per month|/\s?(?:mo|month)\b|monthly|each month|every month", t):
        return "monthly"
    return "unknown"


_KNOWN_CATEGORIES = {
    "netflix": "Streaming", "hulu": "Streaming", "disney": "Streaming", "max": "Streaming",
    "youtube": "Streaming", "primevideo": "Streaming", "peacock": "Streaming", "paramount": "Streaming",
    "spotify": "Music", "applemusic": "Music", "tidal": "Music", "audible": "Education",
    "dropbox": "Cloud Storage", "icloud": "Cloud Storage", "googleone": "Cloud Storage",
    "adobe": "Software", "microsoft": "Software", "github": "Software", "notion": "Productivity",
    "openai": "AI", "chatgpt": "AI", "anthropic": "AI", "claude": "AI",
    "nytimes": "News", "newyorktimes": "News", "wsj": "News", "medium": "News",
    "peloton": "Fitness", "strava": "Fitness", "classpass": "Fitness",
    "doordash": "Food", "uber": "Food", "hellofresh": "Food", "instacart": "Food",
    "amazon": "Shopping", "costco": "Shopping", "walmart": "Shopping",
    "xbox": "Gaming", "playstation": "Gaming", "nintendo": "Gaming",
    "coursera": "Education", "duolingo": "Education", "linkedin": "Education", "masterclass": "Education",
}


def guess_category(merchant: str) -> str | None:
    key = re.sub(r"[^a-z0-9]", "", merchant.lower())
    for name, category in _KNOWN_CATEGORIES.items():
        if name in key:
            return category
    return None


_GENERIC_SENDERS = {"no-reply", "noreply", "billing", "receipts", "support", "info", "team", "account"}


def merchant_from_sender(email: EmailMessage) -> str:
    name = email.sender_name
    # "Spotify <no-reply@spotify.com>" -> "Spotify"; "Billing <billing@notion.so>" -> "Notion"
    if name and name.lower() not in _GENERIC_SENDERS:
        return re.sub(r"\s+(?:billing|receipts?|team|support|payments?)$", "", name, flags=re.IGNORECASE)
    domain = email.sender_domain.split(".")
    root = domain[-2] if len(domain) >= 2 else (domain[0] if domain else "Unknown")
    return root.capitalize()


# ---------------------------------------------------------------- rule-based

class RuleBasedDetector:
    name = "rules"

    def analyze(self, email: EmailMessage) -> Detection | None:
        if not looks_relevant(email):
            return None
        text = f"{email.subject}\n{email.body}"
        if not _SUBSCRIPTION_SIGNAL.search(text):
            return None  # a one-off receipt, not a subscription

        lowered = text.lower()
        if re.search(r"(subscription|membership|plan)[^.]{0,40}(has been |was |is )?cancel(?:l)?ed|"
                     r"cancel(?:l)?ation (?:confirmed|confirmation)", lowered):
            kind = "cancellation"
        elif re.search(r"free trial|trial (?:ends|period|expires|has started)|start(?:ed)? your trial", lowered):
            kind = "trial"
        elif re.search(r"will renew|renews on|upcoming (?:renewal|payment|charge)|reminder", lowered):
            kind = "renewal_notice"
        elif re.search(r"welcome to|thanks for subscribing|you(?:'re| are) subscribed", lowered) \
                and not re.search(r"receipt|charged|payment", lowered):
            kind = "signup"
        else:
            kind = "charge"

        amount, currency = parse_amount(text)
        trial_ends = find_date_after(text, r"trial (?:ends|will end|expires|period ends)(?: on)?") \
            if kind == "trial" else None
        next_charge = find_date_after(
            text, r"(?:renews|will renew|next (?:billing|payment|charge)(?: date)?|will be charged|"
                  r"billed again)(?: on| date)?:?")
        if kind == "trial" and next_charge is None:
            next_charge = trial_ends

        merchant = merchant_from_sender(email)
        confidence = 0.4
        if amount is not None:
            confidence += 0.2
        cycle = detect_cycle(text)
        if cycle != "unknown":
            confidence += 0.2
        if re.search(r"subscription|membership", lowered):
            confidence += 0.1

        return Detection(
            merchant=merchant,
            kind=kind,
            amount=amount,
            currency=currency,
            billing_cycle=cycle,
            next_charge_date=next_charge,
            trial_ends_at=trial_ends,
            category=guess_category(merchant) or guess_category(email.sender_domain),
            confidence=round(min(confidence, 0.95), 2),
        )


# ---------------------------------------------------------------- OpenAI

SYSTEM_PROMPT = """You analyze a single email and decide whether it is evidence of a RECURRING \
subscription (streaming, software, memberships, free trials that convert to paid, etc.).
One-off purchases, shipping notices, newsletters and marketing emails are NOT subscriptions.
If it is a subscription email, extract the details. Use null when a value is not stated.
Dates must be ISO format (YYYY-MM-DD). Amount is the recurring price as a number, without symbols.
merchant is the consumer-facing service name (e.g. "Netflix", "Spotify", "Adobe Creative Cloud")."""

_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["is_subscription", "merchant", "kind", "amount", "currency", "billing_cycle",
                 "next_charge_date", "trial_ends_at", "category", "confidence"],
    "properties": {
        "is_subscription": {"type": "boolean"},
        "merchant": {"type": ["string", "null"]},
        "kind": {"type": "string", "enum": list(KINDS)},
        "amount": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"], "description": "ISO 4217 code"},
        "billing_cycle": {"type": "string", "enum": list(CYCLES)},
        "next_charge_date": {"type": ["string", "null"]},
        "trial_ends_at": {"type": ["string", "null"]},
        "category": {"type": ["string", "null"], "enum": [*CATEGORIES, None]},
        "confidence": {"type": "number", "description": "0 to 1"},
    },
}


def _iso_date(value) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


class OpenAIDetector:
    name = "ai"

    def __init__(self, api_key: str, model: str, base_url: str, http: httpx.Client,
                 fallback: Detector | None = None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.fallback = fallback or RuleBasedDetector()

    def _email_prompt(self, email: EmailMessage) -> str:
        return (
            f"From: {email.sender}\nDate: {email.date.date().isoformat()}\n"
            f"Subject: {email.subject}\n\n{email.body[:4000]}"
        )

    def analyze(self, email: EmailMessage) -> Detection | None:
        if not looks_relevant(email):
            return None
        try:
            data = self._call(email)
        except (httpx.HTTPError, KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
            log.warning("OpenAI detection failed for message %s, using rules: %s", email.id, exc)
            return self.fallback.analyze(email)
        return self._to_detection(data, email)

    def _call(self, email: EmailMessage) -> dict:
        resp = self.http.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": self._email_prompt(email)},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "subscription_detection", "strict": True, "schema": _SCHEMA},
                },
            },
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return json.loads(content)

    @staticmethod
    def _to_detection(data: dict, email: EmailMessage) -> Detection | None:
        if not data.get("is_subscription"):
            return None
        amount = data.get("amount")
        try:
            amount = Decimal(str(amount)).quantize(Decimal("0.01")) if amount is not None else None
        except InvalidOperation:
            amount = None
        kind = data.get("kind") if data.get("kind") in KINDS else "charge"
        cycle = data.get("billing_cycle") if data.get("billing_cycle") in CYCLES else "unknown"
        merchant = (data.get("merchant") or "").strip() or merchant_from_sender(email)
        return Detection(
            merchant=merchant,
            kind=kind,
            amount=amount,
            currency=(data.get("currency") or "USD").upper()[:3],
            billing_cycle=cycle,
            next_charge_date=_iso_date(data.get("next_charge_date")),
            trial_ends_at=_iso_date(data.get("trial_ends_at")),
            category=data.get("category") or guess_category(merchant),
            confidence=max(0.0, min(1.0, float(data.get("confidence") or 0.5))),
        )
