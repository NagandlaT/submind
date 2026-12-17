"""Google OAuth 2.0 (authorization code flow) and a minimal Gmail API client, over plain httpx."""
from urllib.parse import urlencode

import httpx

from app.core.config import settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"

SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.readonly",
]


class GoogleAuthError(Exception):
    pass


def build_authorization_url(state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        # offline + consent => Google returns a refresh token so scans can run later.
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def exchange_code(code: str, http: httpx.Client) -> dict:
    resp = http.post(TOKEN_URL, data={
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    })
    if resp.status_code != 200:
        raise GoogleAuthError(f"token exchange failed: {resp.status_code}")
    return resp.json()


def refresh_access_token(refresh_token: str, http: httpx.Client) -> str:
    resp = http.post(TOKEN_URL, data={
        "refresh_token": refresh_token,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "grant_type": "refresh_token",
    })
    if resp.status_code != 200:
        raise GoogleAuthError("Google access was revoked or expired; please sign in again.")
    return resp.json()["access_token"]


def fetch_userinfo(access_token: str, http: httpx.Client) -> dict:
    resp = http.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    if resp.status_code != 200:
        raise GoogleAuthError(f"userinfo failed: {resp.status_code}")
    return resp.json()


class GmailClient:
    def __init__(self, access_token: str, http: httpx.Client):
        self.http = http
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def list_message_ids(self, query: str, max_messages: int) -> list[str]:
        ids: list[str] = []
        page_token = None
        while len(ids) < max_messages:
            params = {"q": query, "maxResults": min(100, max_messages - len(ids))}
            if page_token:
                params["pageToken"] = page_token
            resp = self.http.get(f"{GMAIL_API}/messages", params=params, headers=self.headers)
            resp.raise_for_status()
            data = resp.json()
            ids.extend(m["id"] for m in data.get("messages", []))
            page_token = data.get("nextPageToken")
            if not page_token:
                break
        return ids[:max_messages]

    def get_message(self, message_id: str) -> dict:
        resp = self.http.get(
            f"{GMAIL_API}/messages/{message_id}", params={"format": "full"}, headers=self.headers
        )
        resp.raise_for_status()
        return resp.json()


# Gmail search: billing-looking mail, excluding social/promotions noise.
GMAIL_QUERY = (
    '(subscription OR renew OR renewal OR "free trial" OR membership OR receipt OR invoice '
    'OR "your plan" OR billing OR "payment received") -category:social -category:promotions'
)
