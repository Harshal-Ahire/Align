"""Gmail + Google Calendar over REST with a stored OAuth refresh token."""
import base64
import hashlib
import hmac
from datetime import date, timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

import httpx

from ..config import settings
from ..secrets_store import decrypt, encrypt
from .. import db

SCOPES = "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/calendar.events"


def _sig(user_id: str) -> str:
    key = (settings().encryption_key or "dev").encode()
    return hmac.new(key, user_id.encode(), hashlib.sha256).hexdigest()[:24]


def make_state(user_id: str) -> str:
    return f"{user_id}.{_sig(user_id)}"


def read_state(state: str) -> str | None:
    user_id, _, sig = state.rpartition(".")
    return user_id if user_id and hmac.compare_digest(sig, _sig(user_id)) else None


def auth_url(user_id: str) -> str:
    s = settings()
    q = {"client_id": s.google_client_id, "redirect_uri": s.google_redirect_uri, "response_type": "code",
         "scope": SCOPES, "access_type": "offline", "prompt": "consent", "state": make_state(user_id)}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(q)


def exchange_code(user_id: str, code: str) -> None:
    s = settings()
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=20, data={
        "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "redirect_uri": s.google_redirect_uri, "grant_type": "authorization_code"})
    r.raise_for_status()
    refresh = r.json().get("refresh_token")
    if not refresh:
        raise RuntimeError("Google did not return a refresh token. Remove Align from your Google account permissions and reconnect.")
    db.save_integration(user_id, "google", encrypt({"refresh_token": refresh}))


def _access_token(user_id: str) -> str:
    blob = db.get_integration(user_id, "google")
    if not blob:
        raise PermissionError("Google is not connected")
    s = settings()
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=20, data={
        "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "refresh_token": decrypt(blob)["refresh_token"], "grant_type": "refresh_token"})
    r.raise_for_status()
    return r.json()["access_token"]


def send_email(user_id: str, to: list[str], subject: str, body: str) -> dict:
    msg = EmailMessage()
    msg["To"], msg["Subject"] = ", ".join(to), subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    r = httpx.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", json={"raw": raw}, timeout=20,
                   headers={"Authorization": f"Bearer {_access_token(user_id)}"})
    r.raise_for_status()
    return {"url": f"https://mail.google.com/mail/u/0/#sent/{r.json().get('id', '')}"}


def create_event(user_id: str, title: str, description: str, due_iso: str) -> dict:
    start = date.fromisoformat(due_iso)
    body = {"summary": title, "description": description, "start": {"date": start.isoformat()},
            "end": {"date": (start + timedelta(days=1)).isoformat()}}
    r = httpx.post("https://www.googleapis.com/calendar/v3/calendars/primary/events", json=body, timeout=20,
                   headers={"Authorization": f"Bearer {_access_token(user_id)}"})
    r.raise_for_status()
    return {"url": r.json().get("htmlLink", "")}
