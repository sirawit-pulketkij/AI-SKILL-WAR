"""Live feed sync: pull each agency feed on its own schedule and hand new items to the normal pipeline.

Code decides what reaches the AI: only Bangkok items that have not ended (see `FeedItem.eligible`),
each item once (keys kept in the feed's sync state), and at most `sync_max_new_per_run` per feed per run.
"""
import asyncio
import inspect
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from .pipeline.airquality import FETCH_FAIL, new_air_quality_notice, run_air_quality
from .pipeline.sources import FeedItem, mwa_url, parse_longdo, parse_mea, parse_mwa
from .pipeline.understand import BKK
from .state import AppState

log = logging.getLogger(__name__)

SEEN_KEEP = 3000
SETTINGS_KEY = "_settings"

StartNotice = Callable[[str, str | None, str], "str | Awaitable[str]"]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    agency: str
    method: str
    every_min: int
    unit: str


SOURCES = [
    Source("air4thai", "ฝุ่น PM2.5", "กรมควบคุมมลพิษ · Air4Thai", "REST · JSON", 60, "สถานี"),
    Source("mwa", "น้ำประปาไม่ไหลและท่อแตก", "การประปานครหลวง · GIS 1125", "REST · JSON", 15, "รายการ"),
    Source("mea", "ไฟฟ้าดับตามแผน", "การไฟฟ้านครหลวง", "อ่านตารางจากหน้าเว็บ", 60, "รายการ"),
    Source("longdo", "ปิดถนนและงานบนถนน", "Longdo Traffic", "REST · JSON", 5, "เหตุการณ์"),
]
BY_ID = {s.id: s for s in SOURCES}

ERR_TIMEOUT = "แหล่งข้อมูลตอบช้าเกินไป จะลองใหม่รอบถัดไป"
ERR_CONNECT = "เชื่อมต่อแหล่งข้อมูลไม่ได้"
ERR_FORMAT = "รูปแบบข้อมูลจากแหล่งเปลี่ยนไป อ่านไม่ได้"
ERR_OTHER = "ซิงค์ไม่สำเร็จ"
ERR_UNKNOWN = "ไม่พบแหล่งข้อมูลนี้"
ERR_BUSY = "กำลังซิงค์แหล่งนี้อยู่"


def friendly_error(e: BaseException) -> str:
    if isinstance(e, httpx.TimeoutException):
        return ERR_TIMEOUT
    if isinstance(e, httpx.HTTPStatusError):
        return f"แหล่งข้อมูลตอบกลับ HTTP {e.response.status_code}"
    if isinstance(e, httpx.HTTPError):
        return ERR_CONNECT
    if isinstance(e, ValueError):
        return ERR_FORMAT
    return ERR_OTHER


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _start_order(it: FeedItem) -> tuple[bool, datetime]:
    return (it.start is None, it.start or datetime.max.replace(tzinfo=BKK))


class Syncer:
    def __init__(self, st: AppState, start_notice: StartNotice):
        self.st = st
        self.start_notice = start_notice
        self.running: set[str] = set()
        self._tasks: set[asyncio.Task] = set()

    # ---------- settings ----------

    def endpoint(self, sid: str, now: datetime) -> str:
        s = self.st.settings
        if sid == "air4thai":
            return s.air4thai_url
        if sid == "mwa":
            return mwa_url(s.mwa_feed_url, now)
        if sid == "mea":
            return s.mea_feed_url
        if sid == "longdo":
            return s.longdo_feed_url
        raise KeyError(sid)

    @property
    def auto(self) -> bool:
        return bool(self.st.db.get_sync_state(SETTINGS_KEY).get("auto", True))

    def set_auto(self, on: bool) -> None:
        body = self.st.db.get_sync_state(SETTINGS_KEY)
        body["auto"] = bool(on)
        self.st.db.save_sync_state(SETTINGS_KEY, body)

    # ---------- fetching ----------

    async def _fetch(self, sid: str, now: datetime) -> list[FeedItem]:
        url = self.endpoint(sid, now)
        headers = {"user-agent": self.st.settings.osm_user_agent}
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as c:
            resp = await c.get(url)
            resp.raise_for_status()
        if sid == "mwa":
            return parse_mwa(resp.text)
        if sid == "mea":
            return parse_mea(resp.text)
        if sid == "longdo":
            return parse_longdo(resp.json())
        raise KeyError(sid)

    async def _hand_off(self, it: FeedItem, sid: str, now: datetime) -> str:
        result = self.start_notice(it.text, it.url or self.endpoint(sid, now), sid)
        if inspect.isawaitable(result):
            result = await result
        return str(result)

    # ---------- one run ----------

    async def run(self, sid: str, trigger: str = "auto") -> dict:
        """One pull of one feed. Never raises: failures are recorded and shown on the sources page."""
        started = datetime.now(BKK)
        t0 = time.monotonic()
        rec = {"source": sid, "trigger": trigger, "started_at": started.isoformat(), "ok": False,
               "fetched": 0, "eligible": 0, "new": 0, "waiting": 0, "notice_ids": [], "error": None, "ms": 0}
        if sid not in BY_ID:
            rec["error"] = ERR_UNKNOWN
            return rec
        if sid in self.running:
            rec["error"] = ERR_BUSY
            return rec
        self.running.add(sid)
        state: dict = {}
        try:
            state = self.st.db.get_sync_state(sid)
            if sid == "air4thai":
                await self._run_air(rec, started)
            else:
                await self._run_feed(sid, rec, state, started)
        except Exception as e:  # never let one feed stop the loop
            log.warning("sync %s failed: %s", sid, type(e).__name__)
            rec["ok"] = False
            rec["error"] = friendly_error(e)
        finally:
            self.running.discard(sid)
            rec["ms"] = int((time.monotonic() - t0) * 1000)
            try:
                self._record(sid, state, rec, started)
            except Exception as e:
                log.error("sync %s could not save its state: %s", sid, type(e).__name__)
        return rec

    async def _run_air(self, rec: dict, now: datetime) -> None:
        n = new_air_quality_notice(now)
        n.origin = "air4thai"
        self.st.db.save_notice(n)
        rec["notice_ids"] = [n.id]
        await run_air_quality(self.st, n.id)
        done = self.st.db.get_notice(n.id)
        fetch = next((t for t in (done.trace if done else []) if t.key == "fetch"), None)
        fetched = len(fetch.data) if fetch is not None and isinstance(fetch.data, list) else 0
        rec.update(fetched=fetched, eligible=fetched, new=1)
        if done is None or done.status == "failed":
            rec["error"] = (done.message if done and done.message else None) or FETCH_FAIL
            return
        rec["ok"] = True

    async def _run_feed(self, sid: str, rec: dict, state: dict, now: datetime) -> None:
        items = await self._fetch(sid, now)
        rec["fetched"] = len(items)
        eligible = [it for it in items if it.eligible(now)]
        rec["eligible"] = len(eligible)
        seen: dict = dict(state.get("seen") or {})
        state["seen"] = seen
        fresh, keys = [], set()
        for it in sorted(eligible, key=_start_order):
            if it.key in seen or it.key in keys:
                continue
            keys.add(it.key)
            fresh.append(it)
        limit = max(0, int(self.st.settings.sync_max_new_per_run))
        batch, rest = fresh[:limit], fresh[limit:]
        for it in batch:
            nid = await self._hand_off(it, sid, now)
            seen[it.key] = nid  # saved even if a later item fails, so it is never sent twice
            rec["notice_ids"].append(nid)
            rec["new"] += 1
        rec["waiting"] = len(rest)
        rec["ok"] = True

    def _record(self, sid: str, state: dict, rec: dict, started: datetime) -> None:
        seen = state.get("seen")
        if isinstance(seen, dict) and len(seen) > SEEN_KEEP:
            state["seen"] = dict(list(seen.items())[-SEEN_KEEP:])
        state["last_run"] = started.isoformat()
        state["last_ok"] = rec["ok"]
        state["last_error"] = rec["error"]
        state["last_counts"] = {k: rec[k] for k in ("fetched", "eligible", "new", "waiting")}
        if rec["ok"]:
            state["last_success"] = started.isoformat()
        self.st.db.save_sync_state(sid, state)
        self.st.db.add_sync_run(sid, rec)

    # ---------- schedule ----------

    def due(self, now: datetime) -> list[str]:
        out = []
        for s in SOURCES:
            if s.id in self.running:
                continue
            last = _parse_iso(self.st.db.get_sync_state(s.id).get("last_run"))
            if last is None or now - last >= timedelta(minutes=s.every_min):
                out.append(s.id)
        return out

    async def loop(self) -> None:
        while True:
            try:
                if self.auto:
                    for sid in self.due(datetime.now(BKK)):
                        task = asyncio.create_task(self.run(sid, "auto"))
                        self._tasks.add(task)
                        task.add_done_callback(self._tasks.discard)
            except Exception as e:
                log.error("sync loop tick failed: %s", type(e).__name__)
            await asyncio.sleep(max(1, self.st.settings.sync_tick_s))

    def status(self, now: datetime) -> dict:
        auto = self.auto
        sources = []
        for s in SOURCES:
            state = self.st.db.get_sync_state(s.id)
            last = _parse_iso(state.get("last_run"))
            every = timedelta(minutes=s.every_min)
            if s.id in self.running:
                status = "running"
            elif last is None:
                status = "never"
            elif state.get("last_ok") is False:
                status = "error"
            elif now - last > every * 1.5:
                status = "stale"
            else:
                status = "ok"
            sources.append({
                "id": s.id, "name": s.name, "agency": s.agency, "method": s.method,
                "every_min": s.every_min, "unit": s.unit, "endpoint": self.endpoint(s.id, now),
                "status": status, "last_run": state.get("last_run"), "last_success": state.get("last_success"),
                "error": state.get("last_error"), "counts": state.get("last_counts"),
                "next_run": _iso(last + every) if auto and last is not None else None,
            })
        return {"auto": auto, "enabled": self.st.settings.sync_enabled, "now": now.isoformat(),
                "sources": sources, "log": self.st.db.list_sync_runs(30)}
