"""Google OAuth (calendar.app.created) and a reconciling sink: desired events vs. deliveries table."""

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from ..config import Settings
from ..db import Database
from ..models import CalendarEvent

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPES = "openid email https://www.googleapis.com/auth/calendar.app.created"
COLOR_BY_CATEGORY = {"water": "7", "power": "5", "road": "6", "pm25": "8"}


class GoogleAuthError(Exception):
    pass


def event_id(key: str) -> str:
    return base64.b32hexencode(hashlib.sha1(key.encode()).digest()).decode().lower().rstrip("=")


def content_hash(e: CalendarEvent) -> str:
    return hashlib.sha1(e.model_dump_json(exclude={"key"}).encode()).hexdigest()


class GoogleCalendar:
    def __init__(self, settings: Settings, db: Database):
        self.s = settings
        self.db = db
        self._fernet = Fernet(settings.token_enc_key.encode()) if settings.token_enc_key else None

    # ----- OAuth -----
    def _sign(self, payload: str) -> str:
        return hmac.new(self.s.session_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]

    def auth_url(self, household_id: str) -> str:
        nonce = secrets.token_urlsafe(8)
        state = f"{household_id}.{nonce}.{self._sign(household_id + nonce)}"
        return AUTH_URL + "?" + urlencode({
            "client_id": self.s.google_client_id, "redirect_uri": self.s.google_redirect_uri, "response_type": "code",
            "scope": SCOPES, "access_type": "offline", "prompt": "consent", "state": state, "include_granted_scopes": "true",
        })

    def verify_state(self, state: str) -> str:
        try:
            hid, nonce, sig = state.split(".")
        except ValueError as e:
            raise GoogleAuthError("bad state") from e
        if not hmac.compare_digest(sig, self._sign(hid + nonce)):
            raise GoogleAuthError("state signature mismatch")
        return hid

    async def connect(self, household_id: str, code: str) -> None:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(TOKEN_URL, data={
                "code": code, "client_id": self.s.google_client_id, "client_secret": self.s.google_client_secret,
                "redirect_uri": self.s.google_redirect_uri, "grant_type": "authorization_code",
            })
            if r.status_code != 200:
                raise GoogleAuthError(f"token exchange failed: {r.text[:200]}")
            tok = r.json()
            refresh = tok.get("refresh_token")
            if not refresh:
                raise GoogleAuthError("no refresh_token returned; remove app access in Google account and retry")
            existing = self.db.get_google_credentials(household_id)
            calendar_id = existing["calendar_id"] if existing else None
            if not calendar_id:
                cr = await c.post(f"{API}/calendars", headers={"authorization": f"Bearer {tok['access_token']}"},
                                  json={"summary": "ปฏิทินเมือง", "description": "ประกาศที่กระทบบ้านคุณ โดยปฏิทินเมือง กรุงเทพ",
                                        "timeZone": "Asia/Bangkok"})
                if cr.status_code not in (200, 201):
                    raise GoogleAuthError(f"create calendar failed: {cr.text[:200]}")
                calendar_id = cr.json()["id"]
        assert self._fernet
        self.db.save_google_credentials(household_id, self._fernet.encrypt(refresh.encode()).decode(), calendar_id, "ok")

    async def _access_token(self, c: httpx.AsyncClient, household_id: str) -> tuple[str, str]:
        cred = self.db.get_google_credentials(household_id)
        if not cred or cred["status"] != "ok" or not self._fernet:
            raise GoogleAuthError("not connected")
        try:
            refresh = self._fernet.decrypt(cred["enc_refresh_token"].encode()).decode()
        except InvalidToken as e:
            raise GoogleAuthError("cannot decrypt token (TOKEN_ENC_KEY changed?)") from e
        r = await c.post(TOKEN_URL, data={"client_id": self.s.google_client_id, "client_secret": self.s.google_client_secret,
                                          "refresh_token": refresh, "grant_type": "refresh_token"})
        if r.status_code != 200:
            if "invalid_grant" in r.text:
                self.db.set_google_status(household_id, "reconnect")
            raise GoogleAuthError(f"refresh failed: {r.text[:200]}")
        return r.json()["access_token"], cred["calendar_id"]

    # ----- Sink -----
    @staticmethod
    def _body(e: CalendarEvent, category: str | None) -> dict:
        body = {
            "id": event_id(e.key), "status": "confirmed", "summary": e.title, "description": e.description, "transparency": "transparent",
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": e.reminder_minutes}]
                          if e.reminder_minutes is not None else []},
            "extendedProperties": {"private": {"citycal_key": e.key}},
        }
        if e.all_day:
            body["start"], body["end"] = {"date": e.start.isoformat()}, {"date": e.end.isoformat()}
        else:
            body["start"] = {"dateTime": e.start.isoformat(), "timeZone": "Asia/Bangkok"}
            body["end"] = {"dateTime": (e.end if e.end > e.start else e.start + timedelta(minutes=15)).isoformat(), "timeZone": "Asia/Bangkok"}
        color = "10" if e.key.split(":")[2] == "act" else COLOR_BY_CATEGORY.get(category or "")
        if color:
            body["colorId"] = color
        return body

    async def sync(self, household_id: str, desired: list[CalendarEvent], categories: dict[str, str],
                   frozen_notices: set[str] = frozenset()) -> dict:
        stats = {"created": 0, "updated": 0, "deleted": 0, "unchanged": 0, "failed": 0}
        delivered = self.db.deliveries_for(household_id)
        async with httpx.AsyncClient(timeout=20) as c:
            token, cal = await self._access_token(c, household_id)
            h = {"authorization": f"Bearer {token}"}
            base = f"{API}/calendars/{cal}/events"
            for e in desired:
                digest = content_hash(e)
                prev = delivered.get(e.key)
                if prev and prev["content_hash"] == digest and prev["status"] == "synced":
                    stats["unchanged"] += 1
                    continue
                body = self._body(e, categories.get(e.notice_id))
                r = await c.post(base, headers=h, json=body)
                kind = "created"
                if r.status_code == 409:
                    r = await c.put(f"{base}/{body['id']}", headers=h, json=body)
                    kind = "updated"
                ok = r.status_code in (200, 201)
                stats[kind if ok else "failed"] += 1
                self.db.upsert_delivery(e.key, household_id, body["id"], digest, "synced" if ok else "failed")
            wanted = {e.key for e in desired}
            for key, row in delivered.items():
                if key not in wanted and key.split(":", 1)[0] not in frozen_notices:
                    r = await c.delete(f"{base}/{row['event_id']}", headers=h)
                    if r.status_code in (200, 204, 404, 410):
                        self.db.delete_delivery(key)
                        stats["deleted"] += 1
        return stats

