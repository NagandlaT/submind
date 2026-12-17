import base64
from datetime import datetime, timezone

from app.services.email_parser import EmailMessage


def make_email(subject: str, body: str, sender: str = "Netflix <info@account.netflix.com>",
               msg_id: str = "m1", date: datetime | None = None) -> EmailMessage:
    name, addr = sender.split(" <")
    return EmailMessage(id=msg_id, sender=sender, sender_name=name, sender_email=addr.rstrip(">"),
                        subject=subject, date=date or datetime(2026, 12, 1, tzinfo=timezone.utc), body=body)


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def gmail_message(msg_id: str, subject: str, body: str, sender: str, date: str,
                  html: bool = False) -> dict:
    part = {"mimeType": "text/html" if html else "text/plain", "body": {"data": b64(body)}}
    return {
        "id": msg_id,
        "snippet": body[:50],
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": date},
            ],
            "parts": [part],
        },
    }
