import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token, encrypt_secret
from app.db.session import get_db
from app.models import User
from app.schemas import AuthConfig, UserOut
from app.services import google
from app.services.http import make_http_client

router = APIRouter(prefix="/api/auth", tags=["auth"])

STATE_COOKIE = "submind_oauth_state"


def _set_session(response: Response, user: User) -> None:
    response.set_cookie(
        settings.SESSION_COOKIE_NAME, create_access_token(user.id),
        max_age=settings.SESSION_TTL_MINUTES * 60, httponly=True, samesite="lax",
        secure=settings.COOKIE_SECURE, path="/",
    )


def _frontend(path: str, **params) -> str:
    query = f"?{urlencode(params)}" if params else ""
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}{query}"


@router.get("/config", response_model=AuthConfig)
def auth_config():
    return AuthConfig(
        google_enabled=settings.google_enabled, demo_enabled=settings.DEMO_MODE, ai_enabled=settings.ai_enabled
    )


@router.get("/google/login")
def google_login():
    if not settings.google_enabled:
        raise HTTPException(503, "Google sign-in is not configured (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET).")
    state = secrets.token_urlsafe(24)
    response = RedirectResponse(google.build_authorization_url(state), status_code=302)
    # The state cookie ties the callback to this browser (CSRF protection).
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax",
                        secure=settings.COOKIE_SECURE, path="/api/auth")
    return response


@router.get("/google/callback")
def google_callback(request: Request, code: str | None = None, state: str | None = None,
                    error: str | None = None, db: Session = Depends(get_db)):
    if error:
        return RedirectResponse(_frontend("/", error=error), status_code=302)
    expected = request.cookies.get(STATE_COOKIE)
    if not code or not state or not expected or not secrets.compare_digest(state, expected):
        return RedirectResponse(_frontend("/", error="invalid_state"), status_code=302)

    try:
        with make_http_client() as http:
            tokens = google.exchange_code(code, http)
            info = google.fetch_userinfo(tokens["access_token"], http)
    except (google.GoogleAuthError, KeyError):
        return RedirectResponse(_frontend("/", error="google_auth_failed"), status_code=302)

    if not info.get("email") or not info.get("email_verified", True):
        return RedirectResponse(_frontend("/", error="email_not_verified"), status_code=302)

    user = db.scalar(select(User).where(User.google_sub == info["sub"])) \
        or db.scalar(select(User).where(User.email == info["email"].lower()))
    if user is None:
        user = User(email=info["email"].lower())
        db.add(user)
    user.google_sub = info["sub"]
    user.name = info.get("name")
    user.picture_url = info.get("picture")
    if tokens.get("refresh_token"):
        user.encrypted_refresh_token = encrypt_secret(tokens["refresh_token"])
    db.commit()

    response = RedirectResponse(_frontend("/dashboard"), status_code=302)
    _set_session(response, user)
    response.delete_cookie(STATE_COOKIE, path="/api/auth")
    return response


@router.post("/demo", response_model=UserOut)
def demo_login(response: Response, db: Session = Depends(get_db)):
    if not settings.DEMO_MODE:
        raise HTTPException(404, "Demo mode is disabled.")
    # Each visitor gets their own throwaway demo account, so demo sessions never see each other's edits.
    user = User(email=f"demo-{secrets.token_hex(6)}@submind.local", name="Demo User", is_demo=True)
    db.add(user)
    db.commit()
    _set_session(response, user)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")


me_router = APIRouter(prefix="/api/me", tags=["account"])


@me_router.get("", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@me_router.delete("", status_code=204)
def delete_account(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Deletes the user and everything derived from their inbox."""
    db.delete(user)
    db.commit()
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")
