from datetime import datetime, timezone

from app.services.email_parser import html_to_text, parse_gmail_message
from tests.helpers import gmail_message


def test_parses_headers_and_plain_body():
    msg = gmail_message("abc", "Your receipt", "Total   $9.99\nper month",
                        "Spotify <no-reply@spotify.com>", "Tue, 01 Dec 2026 10:00:00 +0000")
    email = parse_gmail_message(msg)
    assert email.id == "abc"
    assert email.sender_name == "Spotify"
    assert email.sender_email == "no-reply@spotify.com"
    assert email.sender_domain == "spotify.com"
    assert email.subject == "Your receipt"
    assert email.body == "Total $9.99 per month"
    assert email.date == datetime(2026, 12, 1, 10, tzinfo=timezone.utc)


def test_falls_back_to_html_and_strips_tags_and_scripts():
    msg = gmail_message("h", "Hi", "<html><style>p{}</style><p>Plan: <b>$5</b>&nbsp;/mo</p><script>x()</script>",
                        "A <a@b.com>", "Tue, 01 Dec 2026 10:00:00 +0000", html=True)
    assert parse_gmail_message(msg).body == "Plan: $5 /mo"


def test_bad_date_uses_internal_date():
    msg = gmail_message("d", "s", "b", "A <a@b.com>", "not a date")
    msg["internalDate"] = str(int(datetime(2026, 1, 2, tzinfo=timezone.utc).timestamp() * 1000))
    assert parse_gmail_message(msg).date.date().isoformat() == "2026-01-02"


def test_html_to_text_keeps_line_breaks():
    assert "a\nb" in html_to_text("a<br>b")
