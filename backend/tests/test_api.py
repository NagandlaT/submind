from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.core.security import create_access_token, decrypt_secret, encrypt_secret
from app.models import ProcessedMessage, ScanRun, Subscription, SubscriptionEvent, User
from tests.helpers import gmail_message


def demo_login(client):
    r = client.post("/api/auth/demo")
    assert r.status_code == 200
    return r.json()


# ---------------------------------------------------------------- auth

def test_health_and_config(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/db").json()["db"] == "connected"
    assert client.get("/api/auth/config").json() == {
        "google_enabled": False, "demo_enabled": True, "ai_enabled": False}


def test_protected_routes_require_login(client):
    for path in ("/api/me", "/api/subscriptions", "/api/subscriptions/summary", "/api/scans/latest"):
        assert client.get(path).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_demo_login_sets_session_cookie(client):
    user = demo_login(client)
    assert user["is_demo"] is True and user["email"].endswith("@submind.local")
    assert demo_login(TestClient(app))["id"] != user["id"]  # every visitor gets a fresh demo account
    assert settings.SESSION_COOKIE_NAME in client.cookies
    assert client.get("/api/me").json()["id"] == user["id"]
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401


def test_demo_disabled(client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert client.post("/api/auth/demo").status_code == 404


def test_google_login_not_configured(client):
    assert client.get("/api/auth/google/login", follow_redirects=False).status_code == 503


@pytest.fixture
def google_configured(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "csecret")


def google_handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url.startswith("https://oauth2.googleapis.com/token"):
        form = parse_qs(request.content.decode())
        if form["grant_type"] == ["authorization_code"]:
            assert form["code"] == ["good-code"]
            return httpx.Response(200, json={"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600})
        assert form["refresh_token"] == ["rt-1"]
        return httpx.Response(200, json={"access_token": "at-2", "expires_in": 3600})
    if url.startswith("https://openidconnect.googleapis.com/v1/userinfo"):
        return httpx.Response(200, json={"sub": "g-123", "email": "Teja@Example.com", "email_verified": True,
                                         "name": "Teja", "picture": "https://example.com/p.png"})
    if "/gmail/v1/users/me/messages/" in url:
        assert request.headers["Authorization"] == "Bearer at-2"
        msg_id = url.split("/messages/")[1].split("?")[0]
        return httpx.Response(200, json=GMAIL_MESSAGES[msg_id])
    if "/gmail/v1/users/me/messages" in url:
        assert "newer_than:365d" in request.url.params["q"] or "after:" in request.url.params["q"]
        return httpx.Response(200, json={"messages": [{"id": i} for i in GMAIL_MESSAGES]})
    return httpx.Response(404)


GMAIL_MESSAGES = {
    "g1": gmail_message("g1", "Your Spotify Premium receipt", "Spotify Premium. Total $11.99 /month.",
                        "Spotify <no-reply@spotify.com>", "Mon, 30 Nov 2026 09:00:00 +0000"),
    "g2": gmail_message("g2", "Your order has shipped", "Your package is on the way. Track your package.",
                        "Amazon <ship@amazon.com>", "Tue, 01 Dec 2026 09:00:00 +0000"),
    "g3": gmail_message("g3", "Lunch", "see you at noon", "Friend <f@example.com>",
                        "Tue, 01 Dec 2026 09:00:00 +0000"),
}


def google_sign_in(client):
    r = client.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 302
    location = urlparse(r.headers["location"])
    params = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert "https://www.googleapis.com/auth/gmail.readonly" in params["scope"][0]
    assert params["access_type"] == ["offline"]
    return client.get(f"/api/auth/google/callback?code=good-code&state={params['state'][0]}",
                      follow_redirects=False)


def test_google_oauth_flow_creates_user_and_encrypts_refresh_token(client, db, google_configured, mock_http):
    mock_http(google_handler)
    r = google_sign_in(client)
    assert r.status_code == 302
    assert r.headers["location"] == "http://localhost:3000/dashboard"
    me = client.get("/api/me").json()
    assert me["email"] == "teja@example.com" and me["gmail_connected"] is True

    user = db.scalar(select(User))
    assert user.encrypted_refresh_token != "rt-1"
    assert decrypt_secret(user.encrypted_refresh_token) == "rt-1"


def test_google_callback_rejects_bad_state(client, google_configured, mock_http):
    mock_http(google_handler)
    client.get("/api/auth/google/login", follow_redirects=False)
    r = client.get("/api/auth/google/callback?code=good-code&state=forged", follow_redirects=False)
    assert r.headers["location"].endswith("/?error=invalid_state")
    assert client.get("/api/me").status_code == 401


def test_google_callback_user_denied(client, google_configured):
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert r.headers["location"].endswith("/?error=access_denied")


# ---------------------------------------------------------------- scans

def test_gmail_scan_end_to_end(client, db, google_configured, mock_http):
    mock_http(google_handler)
    google_sign_in(client)
    r = client.post("/api/scans")
    assert r.status_code == 202  # background task runs before TestClient returns
    scan = client.get("/api/scans/latest").json()
    assert scan["status"] == "succeeded", scan
    assert scan["source"] == "gmail" and scan["detector"] == "rules"
    assert scan["emails_scanned"] == 3 and scan["candidates"] == 1 and scan["new_subscriptions"] == 1

    subs = client.get("/api/subscriptions").json()
    assert [(s["merchant"], s["amount"], s["billing_cycle"]) for s in subs] == [("Spotify", "11.99", "monthly")]

    # A second scan is incremental and does not duplicate events.
    client.post("/api/scans")
    assert client.get("/api/scans/latest").json()["emails_scanned"] == 0
    assert len(db.scalars(select(SubscriptionEvent)).all()) == 1


def test_gmail_scan_fails_cleanly_when_google_revoked(client, google_configured, mock_http):
    mock_http(google_handler)
    google_sign_in(client)

    def revoked(request):
        if "oauth2.googleapis.com/token" in str(request.url):
            return httpx.Response(400, json={"error": "invalid_grant"})
        return google_handler(request)

    mock_http(revoked)
    client.post("/api/scans")
    scan = client.get("/api/scans/latest").json()
    assert scan["status"] == "failed" and "sign in again" in scan["error"]


def test_scan_requires_gmail_for_real_users(client, db):
    user = User(email="x@example.com")
    db.add(user)
    db.commit()
    r = client.post("/api/scans", headers={"Authorization": f"Bearer {create_access_token(user.id)}"})
    assert r.status_code == 400


def test_scan_conflict_while_running(client, db):
    me = demo_login(client)
    db.add(ScanRun(user_id=me["id"], status="running", source="demo", detector="rules"))
    db.commit()
    assert client.post("/api/scans").status_code == 409


def test_demo_scan_builds_dashboard(client):
    demo_login(client)
    assert client.post("/api/scans").status_code == 202
    scan = client.get("/api/scans/latest").json()
    assert scan["status"] == "succeeded" and scan["new_subscriptions"] == 8

    subs = {s["merchant"]: s for s in client.get("/api/subscriptions").json()}
    assert set(subs) == {"Netflix", "Spotify", "Adobe", "Notion", "OpenAI", "The New York Times",
                         "Dropbox", "Duolingo"}
    # Two Netflix receipts merge into one subscription carrying the newest price.
    assert subs["Netflix"]["amount"] == "17.99"
    assert subs["Notion"]["status"] == "trial"
    assert subs["The New York Times"]["status"] == "cancelled"
    assert subs["Adobe"]["billing_cycle"] == "yearly" and subs["Adobe"]["monthly_cost"] == "19.99"

    events = client.get(f"/api/subscriptions/{subs['Netflix']['id']}/events").json()
    assert [e["amount"] for e in events] == ["17.99", "15.49"]  # newest first

    summary = client.get("/api/subscriptions/summary").json()
    assert summary["active_count"] == 6 and summary["trial_count"] == 1 and summary["cancelled_count"] == 1
    # 17.99 + 11.99 + 19.99 + 20.00 + 9.99 + 7.00 (83.99 / 12)
    assert summary["monthly_total"] == {"USD": "86.96"}
    assert summary["yearly_total"] == {"USD": "1043.52"}
    upcoming = [u["merchant"] for u in summary["upcoming"]]
    assert upcoming[0] == "Dropbox" and "Notion" in upcoming and "Duolingo" not in upcoming

    # Rescanning the demo inbox finds nothing new.
    client.post("/api/scans")
    assert client.get("/api/scans/latest").json()["emails_scanned"] == 0


# ---------------------------------------------------------------- subscriptions CRUD

def test_manual_subscription_crud(client):
    demo_login(client)
    r = client.post("/api/subscriptions", json={"merchant": "Gym", "amount": "40", "billing_cycle": "monthly",
                                                "category": "Fitness",
                                                "next_charge_date": str(date.today() + timedelta(days=3))})
    assert r.status_code == 201
    sub = r.json()
    assert sub["source"] == "manual" and sub["monthly_cost"] == "40.00"
    assert client.post("/api/subscriptions", json={"merchant": "gym"}).status_code == 409

    r = client.patch(f"/api/subscriptions/{sub['id']}", json={"status": "cancelled"})
    assert r.json()["status"] == "cancelled" and r.json()["next_charge_date"] is None
    assert client.patch(f"/api/subscriptions/{sub['id']}", json={"billing_cycle": "daily"}).status_code == 422

    assert client.delete(f"/api/subscriptions/{sub['id']}").status_code == 204
    assert client.get("/api/subscriptions").json() == []


def test_user_edits_survive_rescans(client, db):
    me = demo_login(client)
    client.post("/api/scans")
    spotify = next(s for s in client.get("/api/subscriptions").json() if s["merchant"] == "Spotify")
    client.patch(f"/api/subscriptions/{spotify['id']}", json={"amount": "5.99", "category": "Family"})

    # Simulate the same merchant showing up again in a new email.
    from app.services.detector import RuleBasedDetector
    from app.services.subscriptions import apply_detection
    from tests.helpers import make_email
    email = make_email("Your Spotify Premium receipt", "Spotify Premium. Total $13.99 /month.",
                       sender="Spotify <no-reply@spotify.com>", msg_id="new-1",
                       date=__import__("datetime").datetime.now(__import__("datetime").timezone.utc))
    user = db.get(User, me["id"])
    apply_detection(db, user, email, RuleBasedDetector().analyze(email), "rules")
    db.commit()

    sub = db.get(Subscription, spotify["id"])
    db.refresh(sub)
    assert str(sub.amount) == "5.99" and sub.category == "Family"


def test_users_cannot_see_each_others_data(client, db):
    demo_login(client)
    client.post("/api/scans")
    sub_id = client.get("/api/subscriptions").json()[0]["id"]

    other = User(email="other@example.com")
    db.add(other)
    db.commit()
    headers = {"Authorization": f"Bearer {create_access_token(other.id)}"}
    client.cookies.clear()
    assert client.get("/api/subscriptions", headers=headers).json() == []
    assert client.patch(f"/api/subscriptions/{sub_id}", json={"amount": "1"}, headers=headers).status_code == 404
    assert client.delete(f"/api/subscriptions/{sub_id}", headers=headers).status_code == 404
    assert client.get(f"/api/subscriptions/{sub_id}/events", headers=headers).status_code == 404


def test_delete_account_removes_everything(client, db):
    demo_login(client)
    client.post("/api/scans")
    assert client.delete("/api/me").status_code == 204
    assert db.scalars(select(User)).all() == []
    assert db.scalars(select(Subscription)).all() == []
    assert db.scalars(select(SubscriptionEvent)).all() == []
    assert db.scalars(select(ScanRun)).all() == []
    assert db.scalars(select(ProcessedMessage)).all() == []


def test_encrypt_roundtrip():
    token = encrypt_secret("hello")
    assert token != "hello" and decrypt_secret(token) == "hello"
    assert decrypt_secret("not-a-token") is None
