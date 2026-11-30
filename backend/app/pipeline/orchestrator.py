"""Run one notice through the 8 traced steps (Requirement 6).

clean → classify (AI) → extract (AI) → guard (code) → ground (AI + OSM tools) → match (code) → advise (AI) → calendar (code).
Every step is saved as a TraceStep the moment it starts and again when it ends, so the admin page shows it live.
The model reads language and writes plans; code decides who is affected. When every model fails the notice gets
the honest FAIL_MSG and keeps its original text; there is no canned output.
"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime

from ..calendar.plan import all_events_for_household, events_for
from ..line import service as line_alerts
from ..llm.base import LLMError
from ..models import Household, HouseholdPlan, Impact, NoticeRecord, NoticeStructured, TraceStep
from ..state import AppState
from . import airquality
from .advise import advise
from .geocode import Grounder
from .match import match_household
from .preprocess import clean_text
from .retention import content_hash, implausible_dates, notice_expired, split_ended
from .understand import BKK, classify, extract, guard_extraction

log = logging.getLogger(__name__)

FAIL_MSG = "ระบบอ่านประกาศนี้ไม่สำเร็จ"
MIN_CHARS = 25
LLM_DOWN = "โมเดลหลักและโมเดลสำรองไม่ตอบสนอง"

MSG_TOO_SHORT = "ข้อความสั้นเกินไป ไม่ใช่ประกาศที่ระบบอ่านได้"
MSG_NOT_NOTICE = "ข้อความนี้ไม่ใช่ประกาศจากหน่วยงาน ระบบจึงไม่ได้ส่งให้บ้านใด"
MSG_OUTSIDE = "ประกาศนี้อยู่นอกกรุงเทพมหานคร ระบบดูแลเฉพาะพื้นที่ในกรุงเทพฯ"
MSG_NO_DATE = "ไม่พบวันที่ในประกาศ ระบบจึงวางลงปฏิทินไม่ได้"
MSG_ENDED = "ประกาศนี้สิ้นสุดไปแล้ว ทุกช่วงเวลาผ่านไปแล้ว จึงไม่ได้ส่งให้บ้านใด"
MSG_NO_AREA = "ไม่พบพื้นที่ที่ระบุในประกาศ ระบบจึงบอกไม่ได้ว่ากระทบบ้านใด"
MSG_NOBODY = "ไม่มีบ้านที่ลงทะเบียนไว้ได้รับผลกระทบจากประกาศนี้"


class Stop(Exception):
    """End the run early with a status (rejected / failed) and a polite Thai message."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Run:
    def __init__(self, st: AppState, n: NoticeRecord):
        self.st = st
        self.n = n

    def save(self) -> None:
        self.st.db.save_notice(self.n)

    @asynccontextmanager
    async def step(self, key: str, title: str, actor: str = "code"):
        t = TraceStep(key=key, title=title, actor=actor, started_at=datetime.now(BKK))
        self.n.trace.append(t)
        self.save()
        t0 = time.monotonic()
        try:
            yield t
        except Stop:
            if t.status == "running":
                t.status = "warn"
            raise
        except LLMError:
            t.status = "failed"
            t.detail = LLM_DOWN
            raise
        except Exception as e:
            t.status = "failed"
            t.detail = f"{type(e).__name__}: {str(e)[:300]}"
            raise
        else:
            if t.status == "running":
                t.status = "ok"
        finally:
            t.ms = int((time.monotonic() - t0) * 1000)
            self.save()


def _affected(impacts: list[Impact]) -> list[Impact]:
    return [i for i in impacts if i.level != "none"]


def _reset(n: NoticeRecord) -> None:
    n.status = "running"
    n.message = None
    n.trace = []
    n.impacts = []
    n.plans = []


async def _finish(r: Run, work) -> None:
    """Await the pipeline body and turn every way it can end into an honest status."""
    n = r.n
    try:
        await work
    except Stop as e:
        n.status = e.status  # type: ignore[assignment]
        n.message = e.message
    except LLMError as e:
        log.warning("notice %s: every model failed: %s", n.id, str(e)[:300])
        n.status, n.message = "failed", FAIL_MSG
    except Exception as e:
        log.exception("notice %s: unexpected error", n.id)
        n.status, n.message = "failed", FAIL_MSG
        n.trace.append(TraceStep(key="error", title="เกิดข้อผิดพลาดในระบบ", status="failed", started_at=datetime.now(BKK),
                                 ms=0, actor="code", detail=f"{type(e).__name__}: {str(e)[:300]}"))
    if n.status != "done":
        r.st.db.cancel_notice_line_alerts(n.id)  # a re-run that no longer reads the notice leaves no LINE alerts behind
    r.save()


async def plan_for_affected(st: AppState, r: Run, notice_for, impacts: list[Impact], households: dict[str, Household],
                            now: datetime) -> None:
    """The `advise` step: one plan per affected household, written concurrently. `notice_for(h)` gives the
    notice the model sees for that household (Air4Thai swaps in the household's own station value)."""
    affected = [i for i in _affected(impacts) if i.household_id in households]
    if not affected:
        return
    async with r.step("advise", "เขียนแผนเฉพาะบ้าน", actor="ai") as t:
        router = st.router()
        results = await asyncio.gather(
            *(advise(router, notice_for(households[i.household_id]), i, households[i.household_id], now) for i in affected),
            return_exceptions=True,
        )
        plans: list[HouseholdPlan] = []
        metas: list[dict] = []
        failed = 0
        for imp, res in zip(affected, results):
            if isinstance(res, BaseException):
                if not isinstance(res, Exception):
                    raise res
                failed += 1
                log.warning("advise failed for %s: %s", imp.household_id, str(res)[:300])
                metas.append({"household_id": imp.household_id, "error": LLM_DOWN if isinstance(res, LLMError) else type(res).__name__})
                continue
            plan, provider, meta = res
            plans.append(plan)
            metas.append({"household_id": imp.household_id, **meta})
            t.provider = t.provider or provider
        r.n.plans = plans
        t.data = metas
        repaired = sum(1 for p in plans if p.coverage_repaired)
        if not plans:
            t.status = "failed"
            t.detail = f"เขียนแผนไม่สำเร็จทั้ง {failed} บ้าน"
            raise Stop("failed", FAIL_MSG)
        t.detail = f"เขียนแผนให้ {len(plans)} บ้าน" + (f" · ซ่อมแผนให้ครอบคลุม {repaired} บ้าน" if repaired else "")
        if failed:
            t.status = "warn"
            t.detail += f" · ไม่สำเร็จ {failed} บ้าน"


async def _pipeline(st: AppState, r: Run, now: datetime) -> None:
    n = r.n
    s_ = st.settings

    async with r.step("clean", "ทำความสะอาดข้อความ") as t:
        text = clean_text(n.raw_text)
        n.clean_text = text
        n.content_hash = n.content_hash or content_hash(text)
        t.detail = f"เหลือ {len(text)} ตัวอักษร จากต้นฉบับ {len(n.raw_text)} ตัวอักษร"
        if len(text) < MIN_CHARS:
            raise Stop("rejected", MSG_TOO_SHORT)

    router = st.router()

    async with r.step("classify", "แยกประเภทประกาศ", actor="ai") as t:
        cls, routed = await classify(router, text)
        t.provider = routed.provider
        t.data = cls.model_dump(mode="json")
        t.detail = cls.reason
        if not cls.is_announcement:
            raise Stop("rejected", MSG_NOT_NOTICE)
        if not cls.in_bangkok_likely:
            raise Stop("rejected", MSG_OUTSIDE)

    async with r.step("extract", "ดึงวันเวลาและพื้นที่", actor="ai") as t:
        out, routed = await extract(router, text, now)
        t.provider = routed.provider
        t.data = out.model_dump(mode="json")
        t.detail = f"{len(out.windows)} ช่วงเวลา · {len(out.areas)} พื้นที่"

    async with r.step("guard", "ตรวจกับต้นฉบับ") as t:
        s, corrections = guard_extraction(out, cls, text, now)
        s.source_url = n.source_url
        ahead, ended = split_ended(s.windows, now)
        warnings = implausible_dates(s.windows, now)
        t.data = {
            "corrections": corrections,
            "date_warnings": warnings,
            "dropped_windows": [w.model_dump(mode="json") for w in ended] if ahead else [],
        }
        n.structured = s
        if not s.windows:
            raise Stop("rejected", MSG_NO_DATE)
        if not ahead:
            raise Stop("rejected", MSG_ENDED)
        if s.category != "pm25" and not s.areas:
            raise Stop("rejected", MSG_NO_AREA)
        if ended:
            s.windows = ahead
            t.status = "warn"
        parts = [f"ตรวจแล้ว {len(s.windows)} ช่วงเวลา · {len(s.areas)} พื้นที่"]
        if corrections:
            parts.append(f"แก้ตามต้นฉบับ {len(corrections)} จุด")
        if ended:
            parts.append(f"ตัดช่วงที่จบไปแล้ว {len(ended)} ช่วง")
        if warnings:
            parts.append(warnings[0])
            t.status = "warn"
        t.detail = " · ".join(parts)

    if s.areas:
        async with r.step("ground", "แปลงพื้นที่เป็นแผนที่", actor="ai") as t:
            t.data = {"tool_calls": [], "geometries": []}

            def progress(tool_log: list[dict]) -> None:
                t.data = {"tool_calls": list(tool_log), "geometries": []}
                r.save()

            grounder = Grounder(router, st.osm, s_.geocode_max_steps, s_.ground_budget_s, on_progress=progress)
            geoms, tool_log, provider = await grounder.ground(s.areas)
            s.geometries = geoms
            t.provider = provider
            t.data = {"tool_calls": tool_log, "geometries": [g.model_dump(mode="json", exclude={"geojson"}) for g in geoms]}
            resolved = sum(1 for g in geoms if g.method not in ("unresolved", "gave_up"))
            t.detail = f"วางบนแผนที่ได้ {resolved} จาก {len(geoms)} พื้นที่ · เรียกเครื่องมือ {len(tool_log)} ครั้ง"
            if resolved < len(geoms):
                t.status = "warn"
                t.detail += " · ส่วนที่เหลือใช้ชื่อถนนและเลขซอยแทน"

    households = {h.id: h for h in st.db.list_households()}
    async with r.step("match", "จับคู่กับบ้านทุกหลัง") as t:
        impacts = [match_household(s, h, s_) for h in households.values()]
        n.impacts = impacts
        t.data = [i.model_dump(mode="json") for i in impacts]
        hit = _affected(impacts)
        t.detail = f"กระทบ {len(hit)} จาก {len(impacts)} บ้าน" if hit else f"ไม่มีบ้านใดได้รับผลกระทบ (ตรวจ {len(impacts)} บ้าน)"

    await plan_for_affected(st, r, lambda h: s, impacts, households, now)
    if not n.plans:
        n.message = MSG_NOBODY

    async with r.step("calendar", "วางลงปฏิทิน") as t:
        await deliver_calendar(st, n, r, t)


async def run_notice(st: AppState, notice_id: str, now: datetime | None = None) -> None:
    n = st.db.get_notice(notice_id)
    if n is None:
        return
    now = now or datetime.now(BKK)
    _reset(n)
    r = Run(st, n)
    r.save()
    await _finish(r, _pipeline(st, r, now))


# ---------- calendar ----------

async def sync_google(st: AppState, h: Household) -> dict:
    """Push this household's current events. Events of expired notices are frozen: never re-sent, never deleted."""
    if st.google is None:
        return {"skipped": True}
    now = datetime.now(BKK)
    notices = [n for n in st.db.list_notices(500) if n.status == "done" and n.structured]
    events = all_events_for_household(notices, h, now)
    categories = {n.id: n.structured.category for n in notices}
    frozen = {n.id for n in notices if notice_expired(n, now)}
    return await st.google.sync(h.id, events, categories, frozen)


async def deliver_calendar(st: AppState, n: NoticeRecord, r: "Run", t: TraceStep) -> None:
    """Mark the notice done and build .ics events / sync Google for every household with a plan."""
    n.status = "done"
    r.save()
    events = 0
    households = 0
    google_ok = 0
    google_failed = 0
    for plan in n.plans:
        h = st.db.get_household(plan.household_id)
        impact = next((i for i in n.impacts if i.household_id == plan.household_id), None)
        if h is None or impact is None:
            continue
        events += len(events_for(n, h, impact, plan))
        households += 1
        if h.google_connected and st.google is not None:
            try:
                await sync_google(st, h)
                google_ok += 1
            except Exception as e:  # never undo the AI result because Google is down
                google_failed += 1
                log.warning("google sync failed for %s: %s", h.id, type(e).__name__)
    line_scheduled = line_alerts.schedule_notice(st, n)
    t.data = {"households": households, "events": events, "google_synced": google_ok, "google_failed": google_failed,
              "line_scheduled": line_scheduled}
    if not households:
        t.detail = "ไม่มีบ้านที่ต้องลงปฏิทิน"
        return
    t.detail = f"วาง {events} รายการลงปฏิทินของ {households} บ้าน (.ics พร้อมใช้)"
    if line_scheduled:
        t.detail += f" · ตั้งเวลาแจ้งกลุ่ม LINE {line_scheduled} ข้อความ"
    if google_ok:
        t.detail += f" · ส่งเข้า Google Calendar {google_ok} บ้าน"
    if google_failed:
        t.status = "warn"
        t.detail += f" · ส่งเข้า Google Calendar ไม่สำเร็จ {google_failed} บ้าน"


# ---------- backfill ----------

_backfill_lock: asyncio.Lock | None = None


def _lock() -> asyncio.Lock:
    global _backfill_lock
    if _backfill_lock is None:
        _backfill_lock = asyncio.Lock()
    return _backfill_lock


async def backfill_household(st: AppState, hid: str, now: datetime | None = None, limit: int = 50) -> list[dict]:
    """Match one household against notices that are already done and still in force, as if it had existed then."""
    async with _lock():
        now = now or datetime.now(BKK)
        h = st.db.get_household(hid)
        if h is None:
            return []
        summary: list[dict] = []
        candidates = [n for n in st.db.list_notices(limit)
                      if n.status == "done" and n.structured and not notice_expired(n, now)]
        for n in candidates:
            s: NoticeStructured = n.structured
            readings = airquality.readings_from_trace(n) if s.category == "pm25" else []
            notice_for_plan = s
            if readings:
                impact, station = airquality.match_air_quality(h, readings, st.settings)
                if station is not None:
                    notice_for_plan = s.model_copy(update={"pm25_value": station.pm25})
            else:
                impact = match_household(s, h, st.settings)
            was = any(i.household_id == hid and i.level != "none" for i in n.impacts) or any(
                p.household_id == hid for p in n.plans)
            if impact.level == "none" and not was:
                continue

            started = datetime.now(BKK)
            t0 = time.monotonic()
            plan: HouseholdPlan | None = None
            provider: str | None = None
            error: str | None = None
            if impact.level != "none":
                try:
                    plan, provider, _meta = await advise(st.router(), notice_for_plan, impact, h, now)
                except Exception as e:
                    error = LLM_DOWN if isinstance(e, LLMError) else type(e).__name__
                    log.warning("backfill plan failed for %s on %s: %s", hid, n.id, str(e)[:300])

            fresh = st.db.get_notice(n.id) or n  # re-read: the model call may have taken a while
            fresh.impacts = [i for i in fresh.impacts if i.household_id != hid] + [impact]
            fresh.plans = [p for p in fresh.plans if p.household_id != hid] + ([plan] if plan else [])
            if plan:
                detail = f"บ้านที่สมัคร/แก้ไขใหม่ได้รับผลกระทบ ({impact.level}) เขียนแผนให้แล้ว"
            elif error:
                detail = f"บ้านที่สมัคร/แก้ไขใหม่ได้รับผลกระทบ ({impact.level}) แต่เขียนแผนไม่สำเร็จ"
            else:
                detail = "บ้านที่แก้ไขอยู่นอกพื้นที่แล้ว ลบแผนเดิมออก"
            fresh.trace.append(TraceStep(
                key="backfill", title="จับคู่ย้อนหลังตอนสมัคร/แก้บ้าน", status="warn" if error else "ok",
                started_at=started, ms=int((time.monotonic() - t0) * 1000), actor="ai" if plan else "code",
                provider=provider, detail=detail,
                data={"household_id": hid, "level": impact.level, "planned": plan is not None, "error": error},
            ))
            st.db.save_notice(fresh)
            line_alerts.schedule_for(st, fresh, h, now)
            summary.append({"notice_id": n.id, "level": impact.level, "planned": plan is not None})

        if summary and h.google_connected and st.google is not None:
            try:
                await sync_google(st, h)
            except Exception as e:
                log.warning("google sync after backfill failed for %s: %s", hid, type(e).__name__)
        return summary
