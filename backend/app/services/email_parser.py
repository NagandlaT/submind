"""Turns Gmail API message resources into plain, analyzable emails."""
import base64
import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime

MAX_BODY_CHARS = 6000


@dataclass
class EmailMessage:
    id: str
    sender: str          # "Netflix <info@account.netflix.com>"
    sender_name: str     # "Netflix"
    sender_email: str    # "info@account.netflix.com"
    subject: str
    date: datetime
    body: str            # plain text, whitespace-collapsed

    @property
    def sender_domain(self) -> str:
        return self.sender_email.rsplit("@", 1)[-1].lower() if "@" in self.sender_email else ""


def _b64url_decode(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_RE = re.compile(r"<(script|style|head)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_WS_RE = re.compile(r"\s+")


def html_to_text(markup: str) -> str:
    markup = _BLOCK_RE.sub(" ", markup)
    markup = re.sub(r"<br\s*/?>|</p>|</div>|</tr>", "\n", markup, flags=re.IGNORECASE)
    return html.unescape(_TAG_RE.sub(" ", markup))


def _collect_parts(payload: dict, mime: str) -> list[str]:
    found = []
    if payload.get("mimeType") == mime and payload.get("body", {}).get("data"):
        found.append(_b64url_decode(payload["body"]["data"]))
    for part in payload.get("parts", []) or []:
        found.extend(_collect_parts(part, mime))
    return found


def extract_body(payload: dict) -> str:
    plain = _collect_parts(payload, "text/plain")
    if plain:
        text = "\n".join(plain)
    else:
        text = html_to_text("\n".join(_collect_parts(payload, "text/html")))
    return _WS_RE.sub(" ", text).strip()[:MAX_BODY_CHARS]


def parse_gmail_message(message: dict) -> EmailMessage:
    payload = message.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    sender = headers.get("from", "")
    name, addr = parseaddr(sender)

    date = None
    if headers.get("date"):
        try:
            date = parsedate_to_datetime(headers["date"])
        except (TypeError, ValueError):
            date = None
    if date is None and message.get("internalDate"):
        date = datetime.fromtimestamp(int(message["internalDate"]) / 1000, tz=timezone.utc)
    if date is None:
        date = datetime.now(timezone.utc)
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)

    body = extract_body(payload) or message.get("snippet", "")
    return EmailMessage(
        id=message["id"],
        sender=sender,
        sender_name=name.strip().strip('"'),
        sender_email=addr.lower(),
        subject=headers.get("subject", "").strip(),
        date=date,
        body=body,
    )
