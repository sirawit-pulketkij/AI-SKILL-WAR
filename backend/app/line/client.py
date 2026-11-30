"""LINE Messaging API over httpx (no SDK), plus webhook signature checks."""
import base64
import hashlib
import hmac
import logging

import httpx

from ..config import Settings

log = logging.getLogger(__name__)


class LineError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"LINE {status}: {message[:200]}")
        self.status = status


def valid_signature(secret: str, body: bytes, signature: str | None) -> bool:
    """x-line-signature = base64(HMAC-SHA256(channel secret, raw body)). An empty secret never validates."""
    if not secret or not signature:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature.strip())


class LineClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self._base = settings.line_api_url.rstrip("/")
        self._token = settings.line_channel_access_token
        self._transport = transport

    async def _call(self, method: str, path: str, json: dict | None = None, headers: dict | None = None) -> dict:
        h = {"authorization": f"Bearer {self._token}", **(headers or {})}
        async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
            r = await c.request(method, f"{self._base}{path}", json=json, headers=h)
        if r.status_code >= 400:
            raise LineError(r.status_code, r.text)
        return r.json() if r.content else {}

    async def reply(self, reply_token: str, messages: list[dict]) -> None:
        await self._call("POST", "/v2/bot/message/reply", {"replyToken": reply_token, "messages": messages})

    async def push(self, to: str, messages: list[dict], retry_key: str | None = None) -> None:
        """retry_key (a UUID) makes LINE accept the same push once; a repeat answers 409, which means already sent."""
        headers = {"X-Line-Retry-Key": retry_key} if retry_key else None
        await self._call("POST", "/v2/bot/message/push", {"to": to, "messages": messages}, headers)

    async def group_summary(self, group_id: str) -> dict:
        return await self._call("GET", f"/v2/bot/group/{group_id}/summary")

    async def group_member_profile(self, group_id: str, user_id: str) -> dict:
        return await self._call("GET", f"/v2/bot/group/{group_id}/member/{user_id}")
