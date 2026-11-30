"""Plan → calendar events (Requirement 5.5). One all-day, free banner per window; actions live in the description."""
from datetime import datetime, timedelta, timezone

from ..models import CalendarEvent, Household, HouseholdPlan, Impact, NoticeRecord, PlannedAction, TimeWindow
from ..pipeline.retention import last_end
from ..pipeline.schedule import _hm

BKK = timezone(timedelta(hours=7))

CATEGORY_TH = {"water": "น้ำประปา", "power": "ไฟฟ้า", "road": "ถนน", "pm25": "ฝุ่น PM2.5", "other": "ประกาศ"}
LEVEL_TH = {"high": "กระทบสูง", "medium": "อาจกระทบ", "low": "อาจกระทบเล็กน้อย", "none": "ไม่กระทบ"}

ORIGINAL_CHARS = 900


def _local(t: datetime) -> datetime:
    return t.astimezone(BKK) if t.tzinfo else t.replace(tzinfo=BKK)


def _window_line(w: TimeWindow) -> str:
    s, e = _local(w.start), _local(w.end)
    if w.all_day:
        return f"ทั้งวัน {s:%d/%m/%Y}"
    return f"{s:%H:%M}–{e:%H:%M} น. {s:%d/%m/%Y}"


def _action_line(a: PlannedAction) -> str:
    t = _local(a.at)
    line = f"• {t:%d/%m %H:%M} {a.title}"
    return line + " (สำคัญมาก)" if a.priority == "critical" else line


def _description(n: NoticeRecord, impact: Impact, plan: HouseholdPlan) -> str:
    s = n.structured
    lines = [plan.headline, ""]
    if plan.summary:
        lines += [plan.summary, ""]
    lines += [_window_line(w) for w in s.windows]

    first_start = min(w.start for w in s.windows)
    end = max(w.end for w in s.windows)
    sections: dict[str, list[str]] = {"ก่อนเกิดเหตุ:": [], "ระหว่างเกิดเหตุ:": [], "หลังเหตุการณ์:": []}
    for a in sorted(plan.actions, key=lambda x: x.at):
        key = "ก่อนเกิดเหตุ:" if a.at < first_start else "หลังเหตุการณ์:" if a.at > end else "ระหว่างเกิดเหตุ:"
        sections[key].append(_action_line(a))
    for head, items in sections.items():
        if items:
            lines += ["", head, *items]

    if impact.reasons:
        lines += ["", "ทำไมเป็นบ้านนี้:", *[f"- {r}" for r in impact.reasons]]
    lines += ["", f"ความมั่นใจ: {round(impact.confidence * 100)}%"]
    source = s.agency or CATEGORY_TH.get(s.category, "ประกาศ")
    lines.append(f"ที่มา: {source}" + (f" {s.source_url}" if s.source_url else ""))
    original = (n.clean_text or n.raw_text or "").strip()
    if original:
        cut = original[:ORIGINAL_CHARS] + ("…" if len(original) > ORIGINAL_CHARS else "")
        lines += ["", "ข้อความต้นฉบับ:", cut]
    return "\n".join(lines)


def events_for(notice: NoticeRecord, h: Household, impact: Impact, plan: HouseholdPlan) -> list[CalendarEvent]:
    s = notice.structured
    if impact.level == "none" or not s or not s.windows:
        return []
    loud = impact.level == "high" or impact.urgent
    remind_at = _hm(h.reminder_time, "20:00")
    reminder = 24 * 60 - (remind_at.hour * 60 + remind_at.minute) if loud else None
    description = _description(notice, impact, plan)
    actions = [{"at": a.at.isoformat(), "title": a.title, "priority": a.priority}
               for a in sorted(plan.actions, key=lambda x: x.at)]

    events: list[CalendarEvent] = []
    used: set[str] = set()
    for w in s.windows:
        start = _local(w.start)
        day = start.date()
        key = f"{notice.id}:{h.id}:banner:{day:%Y-%m-%d}"
        if key in used:  # two windows on one day: keep both banners with distinct keys
            i = 2
            while f"{key}-{i}" in used:
                i += 1
            key = f"{key}-{i}"
        used.add(key)
        title = f"เมือง · {s.title}"
        if not w.all_day:
            title += f" {start:%H:%M}–{_local(w.end):%H:%M}"
        if not loud:
            title += f" ({LEVEL_TH[impact.level]})"
        events.append(CalendarEvent(
            key=key, household_id=h.id, notice_id=notice.id, title=title, description=description,
            start=day, end=day + timedelta(days=1), all_day=True, reminder_minutes=reminder,
            transparent=True, actions=actions,
        ))
    return events


def all_events_for_household(notices: list[NoticeRecord], h: Household, now: datetime | None = None,
                             keep_ended: timedelta = timedelta(0)) -> list[CalendarEvent]:
    """Events from notices still in force at `now` (or ended less than `keep_ended` ago). now=None keeps everything."""
    events: list[CalendarEvent] = []
    for n in notices:
        if n.status != "done" or not n.structured:
            continue
        impact = next((i for i in n.impacts if i.household_id == h.id), None)
        plan = next((p for p in n.plans if p.household_id == h.id), None)
        if impact is None or plan is None:
            continue
        if now is not None:
            end = last_end(n.structured)
            if end is not None and end + keep_ended < now:
                continue
        events += events_for(n, h, impact, plan)
    return events
