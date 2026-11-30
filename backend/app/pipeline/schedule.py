"""Household routine: when the working member is out, when someone sleeps in the day. Pure code."""
from datetime import date, datetime, time, timedelta

from app.models import Household

DAYS_TH = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"]
AWAY_PATTERNS = {"office", "hybrid", "student", "shift_night"}

_WEEKDAYS = [0, 1, 2, 3, 4]
_EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]


def _hm(s: str | None, default: str) -> time:
    try:
        hh, mm = (s or default).strip().split(":")
        return time(min(int(hh), 23), min(int(mm), 59))
    except (ValueError, AttributeError):
        hh, mm = default.split(":")
        return time(int(hh), int(mm))


def _days(start: datetime, end: datetime) -> list[date]:
    """Every calendar day from the day before `start` up to the day of `end`."""
    d = start.date() - timedelta(days=1)
    out = []
    while d <= end.date():
        out.append(d)
        d += timedelta(days=1)
    return out


def _interval(d: date, a: time, b: time, tz) -> tuple[datetime, datetime]:
    s = datetime.combine(d, a, tzinfo=tz)
    e = datetime.combine(d, b, tzinfo=tz)
    if e <= s:  # crosses midnight (night shift, daytime sleep past 24:00)
        e += timedelta(days=1)
    return s, e


def _clip(iv: tuple[datetime, datetime], start: datetime, end: datetime) -> tuple[datetime, datetime] | None:
    s, e = max(iv[0], start), min(iv[1], end)
    return (s, e) if e > s else None


def work_days(h: Household) -> list[int]:
    if h.work_days:
        return sorted(set(h.work_days))
    if h.work_pattern in ("office", "student"):
        return list(_WEEKDAYS)
    if h.work_pattern == "shift_night":
        return list(_EVERY_DAY)
    return []


def away_intervals(h: Household, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Periods inside [start, end] when the household's working member is out of the house."""
    if h.work_pattern not in AWAY_PATTERNS or end <= start:
        return []
    days = set(work_days(h))
    out_t = _hm(h.work_start or h.leave_time, "07:30")
    back_t = _hm(h.work_end or h.return_time, "18:30")
    result = []
    for d in _days(start, end):
        if d.weekday() not in days:
            continue
        c = _clip(_interval(d, out_t, back_t, start.tzinfo), start, end)
        if c:
            result.append(c)
    return result


def _covered(intervals: list[tuple[datetime, datetime]]) -> timedelta:
    total, cur = timedelta(0), None
    for s, e in sorted(intervals):
        if cur is None or s > cur[1]:
            if cur:
                total += cur[1] - cur[0]
            cur = [s, e]
        else:
            cur[1] = max(cur[1], e)
    if cur:
        total += cur[1] - cur[0]
    return total


def presence(h: Household, start: datetime, end: datetime) -> str:
    """"home", "away" or "partly" for the working member during the window."""
    span = end - start
    if span <= timedelta(0):
        return "home"
    away = _covered(away_intervals(h, start, end))
    if away <= timedelta(0):
        return "home"
    if away >= span * 0.9:
        return "away"
    return "partly"


def asleep_during(h: Household, start: datetime, end: datetime) -> bool:
    if not h.sleep_start or not h.sleep_end or end <= start:
        return False
    a, b = _hm(h.sleep_start, "08:00"), _hm(h.sleep_end, "15:00")
    return any(_clip(_interval(d, a, b, start.tzinfo), start, end) for d in _days(start, end))


def describe(h: Household) -> str:
    days = work_days(h)
    if h.work_pattern not in AWAY_PATTERNS or not days:
        text = "อยู่บ้านเกือบตลอด"
    else:
        out_t = h.work_start or h.leave_time
        back_t = h.work_end or h.return_time
        label = "ทุกวัน" if len(days) == 7 else ", ".join(DAYS_TH[d] for d in days)
        text = f"{label} {out_t}–{back_t}"
    if h.sleep_start and h.sleep_end:
        text += f" · นอนกลางวัน {h.sleep_start}–{h.sleep_end}"
    return text
