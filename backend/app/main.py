import asyncio
import json
import re
import logging
import secrets
import uuid
from datetime import datetime, timedelta
from typing import get_args

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import logredact
from .auth import RateLimiter, household_token, is_admin, owns, require_admin
from .calendar.google import GoogleAuthError
from .calendar.ics import to_ics
from .calendar.plan import all_events_for_household
from .config import get_settings
from .dashboard import build_dashboard
from .line import service as line_alerts
from .line.client import valid_signature
from .llm.base import LLMError
from .models import (
    NEED_LABELS_TH, ClassifyOut, CommuteMode, Household, HouseholdIn, Housing, NoticeRecord, WorkPattern,
)
from .pipeline.geocode import Grounder
from .pipeline.geometry import in_bangkok
from .pipeline.orchestrator import backfill_household, run_notice, sync_google
from .pipeline.preprocess import clean_text
from .pipeline.retention import content_hash, last_end, notice_expired
from .pipeline.osm import OSMError, split_soi
from .pipeline.preprocess import html_to_text, pdf_to_text
from .pipeline.understand import BKK, understand_profile
from .reference.districts import BANGKOK_DISTRICTS
from .state import build_state
from .sync import BY_ID as SYNC_SOURCES, Syncer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logredact.install()

settings = get_settings()
state = build_state(settings)
app = FastAPI(title="ปฏิทินเมือง API", version="0.1.0")
_tasks: set[asyncio.Task] = set()


def admin_only(request: Request) -> None:
    require_admin(request, state.settings)


ADMIN = [Depends(admin_only)]

_signup_limit = RateLimiter(20, 3600)
_ai_limit = RateLimiter(8, 60)
_map_limit = RateLimiter(20, 60)
_suggest_limit = RateLimiter(90, 60)
_pair_limit = RateLimiter(10, 3600)


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _backfill(hid: str) -> None:
    if state.settings.backfill_on_signup:
        _spawn(backfill_household(state, hid))


def owned_household(hid: str, request: Request) -> Household:
    """The household if the caller holds its token or is admin. Anything else is a 404, so ids cannot be probed."""
    h = state.db.get_household(hid)
    if h is None or not (is_admin(request, state.settings) or owns(household_token(request), h.ics_token)):
        raise HTTPException(404, "ไม่พบบ้านนี้")
    return h


@app.on_event("startup")
def _fail_interrupted_runs() -> None:
    for n in state.db.list_notices(200):
        if n.status in ("queued", "running"):
            n.status, n.message = "failed", "ระบบอ่านประกาศนี้ไม่สำเร็จ"
            state.db.save_notice(n)


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    logging.getLogger("api").exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "ระบบขัดข้องชั่วคราว ลองอีกครั้ง"})


# ---------- health & reference ----------

@app.get("/api/health")
def health():
    return {
        "ok": True, "llm_provider": settings.llm_provider, "model": settings.gemini_model,
        "fallback": f"{settings.fallback_provider}:{settings.fallback_model}",
        "llm_configured": bool(settings.gemini_api_key) or settings.llm_provider == "fake",
        "google_enabled": settings.google_enabled,
    }


@app.get("/api/health/llm", dependencies=ADMIN)
async def health_llm():
    try:
        out, routed = await state.router().generate_json(
            "Classify the text.", "การประปานครหลวงประกาศน้ำไม่ไหล ถนนพหลโยธิน วันที่ 1 ธันวาคม 2569", ClassifyOut, 0)
        return {"ok": True, "provider": routed.provider, "fell_back": routed.fell_back, "errors": routed.errors, "output": out}
    except LLMError as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)[:400]})


@app.get("/api/reference")
def reference():
    return {
        "districts": BANGKOK_DISTRICTS,
        "needs": NEED_LABELS_TH,
        "housing": list(get_args(Housing)),
        "work_patterns": list(get_args(WorkPattern)),
        "commute_modes": list(get_args(CommuteMode)),
    }


# ---------- households ----------

def _check_in_bangkok(body: HouseholdIn) -> None:
    if not in_bangkok(body.lng, body.lat):
        raise HTTPException(422, "ตำแหน่งบ้านอยู่นอกกรุงเทพฯ ระบบรองรับเฉพาะกรุงเทพมหานคร")


def _new_household(body: HouseholdIn) -> Household:
    return Household(**body.model_dump(), id=uuid.uuid4().hex[:10],
                     ics_token=secrets.token_urlsafe(16), created_at=datetime.now(BKK))


def _public(h: Household) -> dict:
    d = h.model_dump(mode="json")
    cred = state.db.get_google_credentials(h.id)
    d["google_status"] = cred["status"] if cred else None
    return d


@app.post("/api/households", status_code=201)
async def create_household(body: HouseholdIn, request: Request):
    """Returns the household token once; the client keeps it to manage this household."""
    if not is_admin(request, state.settings):
        _signup_limit.check(request)
    _check_in_bangkok(body)
    h = _new_household(body)
    state.db.save_household(h)
    _backfill(h.id)
    return _public(h)


@app.get("/api/households/{hid}")
def get_household(hid: str, request: Request):
    return _public(owned_household(hid, request))


@app.put("/api/households/{hid}")
async def update_household(hid: str, body: HouseholdIn, request: Request):
    h = owned_household(hid, request)
    _check_in_bangkok(body)
    updated = h.model_copy(update=body.model_dump())
    state.db.save_household(updated)
    line_alerts.refresh_household(state, updated)  # new reminder / quiet-hour times move every unsent LINE alert
    _backfill(updated.id)
    return _public(updated)


@app.delete("/api/households/{hid}", status_code=204)
def delete_household(hid: str, request: Request):
    state.db.delete_household(owned_household(hid, request).id)


class UnderstandIn(BaseModel):
    notes: str = Field(min_length=3, max_length=1500)


@app.post("/api/households/understand")
async def understand(body: UnderstandIn, request: Request):
    _ai_limit.check(request)
    try:
        out, provider = await understand_profile(state.router(), body.notes)
    except LLMError:
        raise HTTPException(503, "ระบบอ่านข้อความไม่สำเร็จ ลองอีกครั้ง หรือเลือกจากรายการเองได้")
    return {**out.model_dump(), "labels": {n: NEED_LABELS_TH[n] for n in out.needs}, "provider": provider}


@app.get("/api/places/search")
async def places_search(request: Request, q: str = Query(min_length=2, max_length=100), submit: int = 0):
    """Search-as-you-type: local road/soi index + Photon. Nominatim (no autocomplete allowed) only on an explicit submit."""
    (_map_limit if submit else _suggest_limit).check(request)
    q = q.strip()
    results = state.osm.suggest_roads(q)
    try:
        results += await state.osm.photon_search(q)
    except OSMError:
        pass
    if submit:
        try:
            results += await state.osm.search_place(q, limit=5)
        except OSMError:
            pass
    seen, out = set(), []
    for r in results:
        key = (round(r["lat"], 4), round(r["lng"], 4))
        if key not in seen:
            seen.add(key)
            out.append(r)
    return {"results": out[:8]}


@app.get("/api/places/reverse")
async def places_reverse(request: Request, lat: float, lng: float):
    """Fill road, soi and district from a pinned point (used by "use my location")."""
    _map_limit.check(request)
    if not in_bangkok(lng, lat):
        raise HTTPException(422, "ตำแหน่งนี้อยู่นอกกรุงเทพฯ ระบบรองรับเฉพาะกรุงเทพมหานคร")
    out: dict = {"road": None, "soi_number": None, "district": None}
    near = state.osm.nearest_named_way(lat, lng)
    if near:
        out["road"], out["soi_number"] = split_soi(near[0])
    try:
        address = await state.osm.reverse(lat, lng)
        district = re.sub(r"^เขต\s*", "", address.get("suburb") or address.get("city_district") or "")
        out["district"] = district if district in BANGKOK_DISTRICTS else None
        if not out["road"] and address.get("road"):
            out["road"], out["soi_number"] = split_soi(address["road"])
    except OSMError:
        pass
    return out


class LocateIn(BaseModel):
    road: str
    soi: int | None = None


@app.post("/api/households/locate")
async def locate(body: LocateIn, request: Request):
    _map_limit.check(request)
    grounder = Grounder(None, state.osm, 1)  # OSM tools only, no LLM
    try:
        if body.soi:
            res = await grounder._soi_junction(body.road, body.soi)
        else:
            lines, _ = await state.osm.road_lines(body.road)
            if lines:
                mid = lines[0].interpolate(0.5, normalized=True)
                res = {"found": True, "lat": round(mid.y, 6), "lng": round(mid.x, 6)}
            else:
                res = {"found": False}
    except OSMError:
        raise HTTPException(503, "แผนที่ไม่ตอบสนอง ลองปักหมุดเองบนแผนที่")
    if not res.get("found"):
        raise HTTPException(404, "ไม่พบซอยนี้บนแผนที่ ลองปักหมุดเอง")
    return res


@app.get("/api/households/{hid}/events")
def household_events(hid: str, request: Request):
    h = owned_household(hid, request)
    notices = state.db.list_notices(200)
    events = all_events_for_household(notices, h, datetime.now(BKK))
    titles = {n.id: (n.structured.category if n.structured else None) for n in notices}
    return [{**e.model_dump(mode="json"), "category": titles.get(e.notice_id)} for e in sorted(events, key=lambda e: str(e.start))]


@app.get("/api/households/{hid}/calendar.ics")
def household_ics(hid: str, token: str = Query(...), download: int = 0):
    h = state.db.get_household(hid)
    if not h or not secrets.compare_digest(token, h.ics_token):
        raise HTTPException(404, "ไม่พบปฏิทิน")
    # keep a month of ended notices so subscribed calendars do not lose history the user already saw
    body = to_ics(all_events_for_household(state.db.list_notices(200), h, datetime.now(BKK), keep_ended=timedelta(days=30)))
    headers = {"content-disposition": 'attachment; filename="citycalendar.ics"'} if download else {}
    return PlainTextResponse(body, media_type="text/calendar; charset=utf-8", headers=headers)


def _feed_item(n: NoticeRecord, hid: str) -> dict | None:
    """One notice as this household may see it: the public notice facts plus its own impact and plan only."""
    impact = next((i for i in n.impacts if i.household_id == hid), None)
    if n.status != "done" or n.structured is None or impact is None or impact.level == "none":
        return None
    plan = next((p for p in n.plans if p.household_id == hid), None)
    s = n.structured
    return {
        "id": n.id, "created_at": n.created_at.isoformat(), "expired": notice_expired(n, datetime.now(BKK)),
        "notice": s.model_dump(mode="json", include={
            "agency", "category", "effect", "title", "reason", "windows", "areas", "geometries",
            "agency_advice", "pm25_value", "source_url"}),
        "impact": impact.model_dump(mode="json"),
        "plan": plan.model_dump(mode="json") if plan else None,
    }


@app.get("/api/households/{hid}/feed")
def household_feed(hid: str, request: Request):
    h = owned_household(hid, request)
    items = [x for n in state.db.list_notices(200) if (x := _feed_item(n, h.id))]
    return {"items": items}


@app.get("/api/households/{hid}/feed/{nid}")
def household_feed_item(hid: str, nid: str, request: Request):
    h = owned_household(hid, request)
    n = state.db.get_notice(nid)
    item = _feed_item(n, h.id) if n else None
    if item is None:
        raise HTTPException(404, "ไม่พบประกาศนี้")
    return item


# ---------- notices ----------

class NoticeIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    source_url: str | None = None


def _start(raw: str, source_url: str | None, origin: str | None = None) -> dict:
    digest = content_hash(clean_text(raw))
    for prev in state.db.list_notices(300):
        if prev.content_hash == digest and prev.status in ("queued", "running", "done", "rejected"):
            return {"id": prev.id, "duplicate": True}  # same text already read: reuse the result, no new LLM calls
    n = NoticeRecord(id=uuid.uuid4().hex[:12], raw_text=raw, source_url=source_url, status="queued",
                     created_at=datetime.now(BKK), content_hash=digest, origin=origin)
    state.db.save_notice(n)
    _spawn(_feed_slot(run_notice(state, n.id)) if origin else run_notice(state, n.id))
    return {"id": n.id}


_feed_slots = asyncio.Semaphore(settings.sync_concurrency)


async def _feed_slot(coro) -> None:
    """Feed notices queue for the AI a few at a time so a big first pull cannot exhaust the LLM quota at once."""
    async with _feed_slots:
        await coro


syncer = Syncer(state, lambda raw, url, origin: _start(raw, url, origin)["id"])


@app.on_event("startup")
async def _start_sync() -> None:
    if settings.sync_enabled:
        _spawn(syncer.loop())


@app.get("/api/sync", dependencies=ADMIN)
def sync_status():
    return syncer.status(datetime.now(BKK))


@app.post("/api/sync", status_code=202, dependencies=ADMIN)
async def sync_all():
    for sid in SYNC_SOURCES:
        _spawn(syncer.run(sid, "กดเอง"))
    return {"started": list(SYNC_SOURCES)}


@app.post("/api/sync/{sid}", status_code=202, dependencies=ADMIN)
async def sync_one(sid: str):
    if sid not in SYNC_SOURCES:
        raise HTTPException(404, "ไม่พบแหล่งข้อมูลนี้")
    _spawn(syncer.run(sid, "กดเอง"))
    return {"started": [sid]}


class AutoIn(BaseModel):
    enabled: bool


@app.put("/api/sync/auto", dependencies=ADMIN)
def sync_auto(body: AutoIn):
    syncer.set_auto(body.enabled)
    return {"auto": body.enabled}


@app.post("/api/notices", status_code=202, dependencies=ADMIN)
async def create_notice(body: NoticeIn):
    return _start(body.text, body.source_url)


class FetchIn(BaseModel):
    url: str


@app.post("/api/notices/fetch", status_code=202, dependencies=ADMIN)
async def fetch_notice(body: FetchIn):
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(422, "ลิงก์ต้องขึ้นต้นด้วย http:// หรือ https://")
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"user-agent": settings.osm_user_agent}) as c:
            r = await c.get(body.url)
    except httpx.HTTPError:
        raise HTTPException(422, "เปิดลิงก์นี้ไม่ได้ ลองคัดลอกข้อความประกาศมาวางแทน")
    ctype = r.headers.get("content-type", "")
    text = pdf_to_text(r.content) if "pdf" in ctype else html_to_text(r.text)
    return _start(text, body.url)


@app.post("/api/notices/upload", status_code=202, dependencies=ADMIN)
async def upload_notice(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 8_000_000:
        raise HTTPException(413, "ไฟล์ใหญ่เกิน 8 MB")
    name = (file.filename or "").lower()
    try:
        if name.endswith(".pdf") or data[:4] == b"%PDF":
            text = pdf_to_text(data)
        else:
            text = data.decode("utf-8", errors="ignore")
            if name.endswith((".html", ".htm")):
                text = html_to_text(text)
    except Exception:
        raise HTTPException(422, "อ่านไฟล์นี้ไม่ได้ ลองคัดลอกข้อความมาวางแทน")
    if not text.strip():
        raise HTTPException(422, "ไม่พบข้อความในไฟล์ (อาจเป็นภาพสแกน) ลองคัดลอกข้อความมาวางแทน")
    return _start(text, None)


@app.get("/api/notices", dependencies=ADMIN)
def list_notices():
    now = datetime.now(BKK)
    return [
        {"id": n.id, "status": n.status, "created_at": n.created_at, "message": n.message,
         "expired": notice_expired(n, now), "ends_at": last_end(n.structured),
         "title": n.structured.title if n.structured else n.raw_text[:60],
         "category": n.structured.category if n.structured else None, "origin": n.origin,
         "affected": sum(1 for i in n.impacts if i.level != "none")}
        for n in state.db.list_notices(50)
    ]


@app.get("/api/notices/{nid}", dependencies=ADMIN)
def get_notice(nid: str):
    n = state.db.get_notice(nid)
    if not n:
        raise HTTPException(404, "ไม่พบประกาศนี้")
    d = n.model_dump(mode="json")
    d["households"] = {h.id: _notice_household(h) for h in state.db.list_households() if h.id in {i.household_id for i in n.impacts}}
    return d


def _notice_household(h: Household) -> dict:
    """Households appear without name, address or token: the admin sees the district and needs, not the people."""
    return {"name": f"บ้านผู้ใช้ · เขต{h.district}", "lat": round(h.lat, 3), "lng": round(h.lng, 3),
            "district": h.district, "needs": h.all_needs, "google_connected": h.google_connected}


@app.get("/api/admin/dashboard", dependencies=ADMIN)
def admin_dashboard():
    try:
        primary = state.router().primary.name
    except LLMError:
        primary = ""
    return build_dashboard(state.db.list_households(), state.db.list_notices(200), datetime.now(BKK), primary)


@app.delete("/api/notices/{nid}", status_code=204, dependencies=ADMIN)
def delete_notice(nid: str):
    if not state.db.get_notice(nid):
        raise HTTPException(404, "ไม่พบประกาศนี้")
    state.db.delete_notice(nid)


# ---------- Google Calendar ----------

@app.post("/api/households/{hid}/google/start")
def google_start(hid: str, request: Request):
    """Returns the Google consent URL; the client navigates there. Keeps the household token out of URLs."""
    h = owned_household(hid, request)
    if not state.google:
        raise HTTPException(400, "ยังไม่ได้ตั้งค่า Google Calendar (ดู USER_GUIDE) ใช้ลิงก์ .ics แทนได้")
    return {"url": state.google.auth_url(h.id)}


@app.get("/api/auth/google/callback")
async def google_callback(code: str | None = None, state_: str | None = Query(None, alias="state"), error: str | None = None):
    base = settings.public_url.rstrip("/")
    if not state.google or not state_:
        return RedirectResponse(f"{base}/households?google=error")
    try:
        hid = state.google.verify_state(state_)
    except GoogleAuthError:
        return RedirectResponse(f"{base}/households?google=error")
    if error or not code:
        return RedirectResponse(f"{base}/households/{hid}?google=denied")
    try:
        await state.google.connect(hid, code)
    except GoogleAuthError as e:
        logging.getLogger("google").warning("connect failed: %s", e)
        return RedirectResponse(f"{base}/households/{hid}?google=error")
    h = state.db.get_household(hid)
    if h:
        h.google_connected = True
        state.db.save_household(h)
        await _sync(h)
    return RedirectResponse(f"{base}/households/{hid}?google=connected")


async def _sync(h: Household) -> dict:
    return await sync_google(state, h)


@app.post("/api/households/{hid}/google/sync")
async def google_sync(hid: str, request: Request):
    h = owned_household(hid, request)
    if not state.google or not h.google_connected:
        raise HTTPException(400, "บ้านนี้ยังไม่ได้เชื่อม Google Calendar")
    try:
        return await _sync(h)
    except GoogleAuthError:
        raise HTTPException(409, "การเชื่อม Google หมดอายุ กดเชื่อมใหม่อีกครั้ง")


# ---------- LINE family group ----------

@app.post("/api/households/{hid}/line/pair-code", status_code=201)
def line_pair_code(hid: str, request: Request):
    """A one-time 6-digit code, valid for LINE_PAIR_TTL_MIN minutes; the family types it in their LINE group."""
    h = owned_household(hid, request)
    if not is_admin(request, state.settings):
        _pair_limit.check(request)
    return line_alerts.new_pair_code(state, h.id)


@app.get("/api/households/{hid}/line/status")
def line_status(hid: str, request: Request):
    return line_alerts.status(state, owned_household(hid, request))


@app.post("/api/admin/line/send-now", dependencies=ADMIN)
async def line_send_now():
    """Demo trigger: push the next waiting LINE alert of every household now, without waiting for its time."""
    if state.line is None:
        raise HTTPException(409, "ยังไม่ได้ตั้งค่า LINE บนเซิร์ฟเวอร์")
    return {"results": await line_alerts.send_now(state)}


@app.post("/api/line/webhook")
@app.post("/line/webhook")
async def line_webhook(request: Request):
    """Check x-line-signature on the raw body, answer 200 at once, handle the events in the background."""
    raw = await request.body()
    if not valid_signature(state.settings.line_channel_secret, raw, request.headers.get("x-line-signature")):
        raise HTTPException(401, "invalid signature")
    try:
        events = (json.loads(raw) or {}).get("events", [])
    except ValueError:
        raise HTTPException(400, "invalid body")
    if events:
        _spawn(line_alerts.handle_events(state, events))
    return {}


@app.on_event("startup")
async def _start_line_dispatch() -> None:
    if state.line is not None:
        _spawn(line_alerts.loop(state))
