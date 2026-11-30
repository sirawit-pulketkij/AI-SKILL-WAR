"""When each LINE message goes out. Pure code: every time of day comes from the household settings.

Kinds per (household, notice):
- "first": the full message, the night before the first window at `reminder_time`; right away if that has passed.
- "morning:YYYY-MM-DD": a short reminder at `morning_reminder_time` on each day the event touches.
Quiet hours (`quiet_start`–`quiet_end`) push a send to `quiet_end`, unless that would land after the event has
started, in which case a late warning beats none and the original time stays.
"""
from datetime import date, datetime, time, timedelta

from ..models import Household, TimeWindow
from ..pipeline.schedule import _hm
from ..pipeline.understand import BKK

MIN_GAP = timedelta(hours=2)  # a morning reminder this soon after the first message adds nothing


def _local(t: datetime) -> datetime:
    return t.astimezone(BKK) if t.tzinfo else t.replace(tzinfo=BKK)


def in_quiet(t: datetime, h: Household) -> bool:
    t = _local(t)
    qs, qe = _hm(h.quiet_start, "22:00"), _hm(h.quiet_end, "06:00")
    if qs == qe:
        return False
    now = t.time()
    return qs <= now < qe if qs < qe else (now >= qs or now < qe)


def after_quiet(t: datetime, h: Household) -> datetime:
    """`t` itself, or the next quiet_end if `t` falls inside quiet hours."""
    t = _local(t)
    if not in_quiet(t, h):
        return t
    end = datetime.combine(t.date(), _hm(h.quiet_end, "06:00"), tzinfo=BKK)
    return end if end > t else end + timedelta(days=1)


def _respect_quiet(t: datetime, h: Household, deadline: datetime) -> datetime:
    shifted = after_quiet(t, h)
    return shifted if shifted < deadline else t


def _days(w: TimeWindow) -> list[date]:
    s, e = _local(w.start), _local(w.end)
    last = (e - timedelta(microseconds=1)).date() if e > s else s.date()  # an end at 00:00 belongs to the day before
    out, d = [], s.date()
    while d <= last:
        out.append(d)
        d += timedelta(days=1)
    return out


def plan_sends(h: Household, windows: list[TimeWindow], now: datetime) -> dict[str, datetime]:
    """kind → send time (Bangkok). Empty when every window has already ended."""
    now = _local(now)
    live = [w for w in windows if _local(w.end) > now]
    if not live:
        return {}
    first_start = min(_local(w.start) for w in live)

    night = datetime.combine(first_start.date() - timedelta(days=1), _hm(h.reminder_time, "20:00"), tzinfo=BKK)
    first = max(night, now)
    first = _respect_quiet(first, h, first_start) if first < first_start else first
    sends: dict[str, datetime] = {"first": first}

    morning_at: time = _hm(h.morning_reminder_time, "07:00")
    for w in live:
        start, end = _local(w.start), _local(w.end)
        for d in _days(w):
            t = datetime.combine(d, morning_at, tzinfo=BKK)
            if d == start.date() and not w.all_day and t >= start:
                continue  # the event already started; the first message covered it
            if t >= end or t <= now:
                continue
            t = _respect_quiet(t, h, end)
            if abs(t - first) < MIN_GAP:
                continue
            key = f"morning:{d.isoformat()}"
            if key not in sends:
                sends[key] = t
    return sends
