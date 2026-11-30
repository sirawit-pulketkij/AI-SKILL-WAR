"""LINE family group: pairing, webhook events, alert scheduling and the once-a-minute sender.

Code decides who gets an alert (the household's plan from the pipeline) and when (line/schedule.py, from the
household settings). The message is built from the stored plan at send time, so a new call name applies at once.
"""
import asyncio
import logging
import re
import secrets
import time
import uuid
from collections import deque
from datetime import datetime, timedelta

from ..models import Household, HouseholdPlan, Impact, NoticeRecord
from ..pipeline.retention import notice_expired
from ..pipeline.understand import BKK
from ..state import AppState
from . import messages as M
from .client import LineError
from .schedule import plan_sends

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(minutes=2)
_PRIORITY = {"critical": 0, "important": 1, "nice": 2}
_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_CODE = re.compile(r"(?<!\d)\d{6}(?!\d)")


def _now() -> datetime:
    return datetime.now(BKK)


def _bkk_iso(s: str | None) -> str | None:
    return datetime.fromisoformat(s).astimezone(BKK).isoformat() if s else None


# ---------- pairing ----------

def new_pair_code(st: AppState, hid: str, now: datetime | None = None) -> dict:
    now = now or _now()
    expires = now + timedelta(minutes=st.settings.line_pair_ttl_min)
    for _ in range(20):
        code = f"{secrets.randbelow(1_000_000):06d}"
        if st.db.create_pair_code(code, hid, expires):
            return {"code": code, "command": f"เชื่อมบ้าน {code}", "expires_at": expires.astimezone(BKK).isoformat()}
    raise RuntimeError("could not allocate a pairing code")


def find_code(text: str) -> str | None:
    """The 6-digit code in a group message; spaces, dashes and Thai digits are forgiven ("เชื่อมบ้าน 482 913")."""
    t = re.sub(r"[\s\-–.,]", "", (text or "").translate(_THAI_DIGITS))
    m = _CODE.search(t)
    return m.group(0) if m else None


def wants_pairing(text: str) -> bool:
    t = re.sub(r"\s", "", (text or "").translate(_THAI_DIGITS))
    return "เชื่อม" in t or bool(re.fullmatch(r"\d{6}", re.sub(r"[\-–.,]", "", t)))


def add_friend_url(st: AppState) -> str | None:
    bid = st.settings.line_basic_id_clean
    return f"https://line.me/R/ti/p/@{bid}" if bid else None


KIND_TH = {"first": "แจ้งเตือนหลัก", "morning": "เตือนเช้าวันจริง"}


def status(st: AppState, h: Household) -> dict:
    g = st.db.latest_line_group(h.id)
    upcoming = []
    for a in st.db.line_alerts_for(h.id, ("pending",)):
        p = a["payload"]
        upcoming.append({
            "id": a["id"], "kind": a["kind"].split(":")[0], "kind_label": KIND_TH.get(a["kind"].split(":")[0], a["kind"]),
            "send_at": _bkk_iso(a["send_at"]), "notice_id": a["notice_id"], "title": p.get("title"),
            "category": p.get("category"),
        })
    return {
        "configured": st.settings.line_enabled,
        "add_friend_url": add_friend_url(st),
        "basic_id": f"@{st.settings.line_basic_id_clean}" if st.settings.line_basic_id_clean else None,
        "group": None if g is None else {
            "name": g["group_name"] or "กลุ่ม LINE ครอบครัว", "active": bool(g["active"]),
            "linked_at": _bkk_iso(g["linked_at"]), "left_at": _bkk_iso(g["left_at"]),
        },
        "upcoming": upcoming,
    }


# ---------- alert scheduling ----------

def _payload(n: NoticeRecord, impact: Impact, plan: HouseholdPlan) -> dict:
    s = n.structured
    acts = sorted(plan.actions, key=lambda a: (_PRIORITY.get(a.priority, 3), a.at))
    return {
        "title": s.title, "category": s.category, "effect": s.effect, "level": impact.level, "urgent": impact.urgent,
        "headline": plan.headline,
        "windows": [{"start": w.start.isoformat(), "end": w.end.isoformat(), "all_day": w.all_day} for w in s.windows],
        "actions": [a.title for a in acts],
    }


def schedule_for(st: AppState, n: NoticeRecord, h: Household, now: datetime | None = None) -> dict[str, datetime]:
    """Create or move this household's alerts for one notice; alerts it no longer needs are cancelled."""
    now = now or _now()
    impact = next((i for i in n.impacts if i.household_id == h.id), None)
    plan = next((p for p in n.plans if p.household_id == h.id), None)
    if n.status != "done" or not n.structured or impact is None or impact.level == "none" or plan is None:
        st.db.cancel_line_alerts(h.id, n.id)
        return {}
    sends = plan_sends(h, n.structured.windows, now)
    payload = _payload(n, impact, plan)
    for kind, at in sends.items():
        st.db.upsert_line_alert(str(uuid.uuid4()), h.id, n.id, kind, at, payload)
    st.db.cancel_line_alerts(h.id, n.id, keep_kinds=set(sends))
    return sends


def schedule_notice(st: AppState, n: NoticeRecord, now: datetime | None = None) -> int:
    """After a pipeline run: alerts for every planned household, cancel for households no longer affected."""
    now = now or _now()
    count = 0
    hids = {p.household_id for p in n.plans} | {i.household_id for i in n.impacts}
    for hid in hids:
        h = st.db.get_household(hid)
        if h is not None:
            count += len(schedule_for(st, n, h, now))
    return count


def refresh_household(st: AppState, h: Household, now: datetime | None = None) -> int:
    """Settings changed (or a group was just linked): recompute send_at for everything not yet sent."""
    now = now or _now()
    count = 0
    for n in st.db.list_notices(200):
        if n.status == "done" and n.structured and not notice_expired(n, now) and any(p.household_id == h.id for p in n.plans):
            count += len(schedule_for(st, n, h, now))
    return count


# ---------- sender ----------

async def _send_one(st: AppState, a: dict, now: datetime) -> str:
    h = st.db.get_household(a["household_id"])
    if h is None:
        st.db.update_line_alert(a["id"], status="cancelled")
        return "cancelled"
    ends = [datetime.fromisoformat(w["end"]) for w in a["payload"].get("windows", [])]
    if ends and max(ends) <= now:
        st.db.update_line_alert(a["id"], status="expired")
        return "expired"
    g = st.db.latest_line_group(h.id)
    if g is None or not g["active"]:
        st.db.update_line_alert(a["id"], status="no_group", error="ยังไม่ได้เชื่อมกลุ่ม LINE")
        return "no_group"
    msg = M.alert_message(a["kind"], a["payload"], a["id"], h.elder_call_name, now)
    try:
        await st.line.push(g["group_id"], [msg], retry_key=a["id"])
    except LineError as e:
        if e.status == 409:  # LINE already accepted this retry key
            st.db.update_line_alert(a["id"], status="sent", group_id=g["group_id"], sent_at=now, error=None)
            return "sent"
        retry = e.status >= 500 or e.status == 429
        return _failed(st, a, str(e), retry, now)
    except Exception as e:  # network
        return _failed(st, a, type(e).__name__, True, now)
    st.db.update_line_alert(a["id"], status="sent", group_id=g["group_id"], sent_at=now, error=None)
    return "sent"


def _failed(st: AppState, a: dict, error: str, retry: bool, now: datetime) -> str:
    log.warning("line push failed for alert %s: %s", a["id"], error[:200])
    if retry and a["attempts"] + 1 < MAX_ATTEMPTS:
        st.db.update_line_alert(a["id"], status="pending", send_at=now + RETRY_AFTER, error=error[:300])
        return "retry"
    st.db.update_line_alert(a["id"], status="failed", error=error[:300])
    return "failed"


async def dispatch_due(st: AppState, now: datetime | None = None) -> dict[str, int]:
    """Send every alert whose time has come. The atomic claim means two runners never send the same row."""
    now = now or _now()
    out: dict[str, int] = {}
    if st.line is None:
        return out
    for a in st.db.due_line_alerts(now):
        if not st.db.claim_line_alert(a["id"]):
            continue
        result = await _send_one(st, a, now)
        out[result] = out.get(result, 0) + 1
    return out


async def send_now(st: AppState, now: datetime | None = None) -> dict[str, int]:
    """Admin demo trigger: send the next alert of every household + notice now instead of at its scheduled time.
    Uses the same claim and retry key as the scheduled sender, so a row is never sent twice."""
    now = now or _now()
    out: dict[str, int] = {}
    if st.line is None:
        return out
    for a in st.db.next_line_alerts():
        if a["status"] == "no_group":
            st.db.update_line_alert(a["id"], status="pending")
        if not st.db.claim_line_alert(a["id"]):
            continue
        result = await _send_one(st, a, now)
        out[result] = out.get(result, 0) + 1
    return out


async def loop(st: AppState) -> None:
    st.db.recover_sending_line_alerts()
    while True:
        try:
            await dispatch_due(st)
        except Exception:
            log.exception("line dispatch failed")
        await asyncio.sleep(st.settings.line_dispatch_tick_s)


# ---------- webhook ----------

_seen: deque[str] = deque(maxlen=2000)
_bad_tries: dict[str, list[float]] = {}
BAD_TRY_LIMIT = 5
BAD_TRY_WINDOW_S = 15 * 60


def _too_many_tries(group_id: str) -> bool:
    now = time.monotonic()
    tries = [t for t in _bad_tries.get(group_id, []) if now - t < BAD_TRY_WINDOW_S]
    _bad_tries[group_id] = tries
    return len(tries) >= BAD_TRY_LIMIT


async def _reply(st: AppState, ev: dict, messages: list[dict]) -> None:
    token = ev.get("replyToken")
    if not token or st.line is None:
        return
    try:
        await st.line.reply(token, messages)
    except Exception as e:
        log.warning("line reply failed: %s", str(e)[:200])


async def _remember_member(st: AppState, group_id: str, user_id: str | None) -> dict | None:
    if not user_id:
        return None
    known = st.db.get_line_member(group_id, user_id)
    name = None
    if (known is None or not known["display_name"]) and st.line is not None:
        try:
            name = (await st.line.group_member_profile(group_id, user_id)).get("displayName")
        except Exception as e:
            log.info("line member profile unavailable: %s", str(e)[:120])
    st.db.upsert_line_member(group_id, user_id, name)
    return st.db.get_line_member(group_id, user_id)


async def _pair(st: AppState, ev: dict, group_id: str, code: str) -> None:
    now = _now()
    if _too_many_tries(group_id):
        await _reply(st, ev, [M.text(M.SLOW_DOWN_TEXT)])
        return
    hid = st.db.take_pair_code(code, now)
    h = st.db.get_household(hid) if hid else None
    if h is None:
        _bad_tries.setdefault(group_id, []).append(time.monotonic())
        await _reply(st, ev, [M.text(M.BAD_CODE_TEXT)])
        return
    name = None
    if st.line is not None:
        try:
            name = (await st.line.group_summary(group_id)).get("groupName")
        except Exception as e:
            log.info("line group summary unavailable: %s", str(e)[:120])
    st.db.link_group(group_id, h.id, name, now)
    refresh_household(st, h, now)  # alerts that found no group before can go out now
    await _reply(st, ev, [M.text(M.linked_text(h.name, h.reminder_time))])


async def _postback(st: AppState, ev: dict, group_id: str, user_id: str | None) -> None:
    action, _, alert_id = (ev.get("postback", {}).get("data") or "").partition(":")
    if action not in ("ack", "help") or not alert_id:
        return
    a = st.db.get_line_alert(alert_id)
    if a is None or a["group_id"] != group_id:  # a button from another group's message does nothing here
        return
    member = await _remember_member(st, group_id, user_id)
    name = member["display_name"] if member else None
    now = _now()
    if action == "ack":
        st.db.update_line_alert(alert_id, acked_by=user_id, acked_at=now)
        await _reply(st, ev, [M.text(M.ack_text(name))])
    else:
        st.db.update_line_alert(alert_id, help_by=user_id, help_at=now)
        await _reply(st, ev, [M.text(M.help_text(name))])


async def handle_event(st: AppState, ev: dict) -> None:
    eid = ev.get("webhookEventId")
    if eid:
        if eid in _seen:
            return  # LINE redelivery of an event we already handled
        _seen.append(eid)
    kind = ev.get("type")
    src = ev.get("source") or {}
    group_id = src.get("groupId") if src.get("type") == "group" else None
    user_id = src.get("userId")

    if kind == "join":
        await _reply(st, ev, [M.text(M.JOIN_TEXT if group_id else M.NOT_GROUP_TEXT)])
    elif kind == "leave":
        if group_id:
            st.db.set_line_group_inactive(group_id, _now())
    elif kind == "message":
        msg = ev.get("message") or {}
        if not group_id:
            if src.get("type") == "user" and msg.get("type") == "text":
                await _reply(st, ev, [M.text(M.NOT_GROUP_TEXT)])
            return
        await _remember_member(st, group_id, user_id)
        if msg.get("type") != "text" or not wants_pairing(msg.get("text", "")):
            return  # ordinary family chat: stay silent
        code = find_code(msg.get("text", ""))
        if code:
            await _pair(st, ev, group_id, code)
        else:
            await _reply(st, ev, [M.text(M.JOIN_TEXT)])
    elif kind == "postback" and group_id:
        await _postback(st, ev, group_id, user_id)
    elif kind == "follow":
        await _reply(st, ev, [M.text(M.NOT_GROUP_TEXT)])


async def handle_events(st: AppState, events: list[dict]) -> None:
    for ev in events:
        try:
            await handle_event(st, ev)
        except Exception:
            log.exception("line event failed (%s)", ev.get("type"))

