"""Notice age rules (Requirement 5.6). Pure code.
A window whose end is at or after `now` is still ahead or ongoing; a notice expires when every window has ended.
"""
import hashlib
from datetime import datetime, timedelta

from ..models import NoticeRecord, NoticeStructured, TimeWindow

PAST_LIMIT = timedelta(days=365)
FUTURE_LIMIT = timedelta(days=90)


def is_expired(s: NoticeStructured | None, now: datetime) -> bool:
    return bool(s and s.windows) and all(w.end < now for w in s.windows)


def notice_expired(n: NoticeRecord, now: datetime) -> bool:
    return is_expired(n.structured, now)


def last_end(s: NoticeStructured | None) -> datetime | None:
    if not s or not s.windows:
        return None
    return max(w.end for w in s.windows)


def split_ended(windows: list[TimeWindow], now: datetime) -> tuple[list[TimeWindow], list[TimeWindow]]:
    """(still ahead or ongoing, already ended)."""
    ahead = [w for w in windows if w.end >= now]
    ended = [w for w in windows if w.end < now]
    return ahead, ended


def implausible_dates(windows: list[TimeWindow], now: datetime) -> list[str]:
    warnings: list[str] = []
    for w in windows:
        day = w.start.strftime("%d/%m/%Y")
        if w.start < now - PAST_LIMIT:
            msg = f"วันที่ {day} เก่ากว่า 1 ปี อาจอ่านปีผิด"
        elif w.start > now + FUTURE_LIMIT:
            msg = f"วันที่ {day} อยู่ไกลเกิน 90 วันข้างหน้า อาจอ่านปีผิด"
        else:
            continue
        if msg not in warnings:
            warnings.append(msg)
    return warnings


def content_hash(clean_text: str) -> str:
    normalised = " ".join((clean_text or "").split())
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()
