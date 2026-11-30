"""Live feed parsers (pure code, no AI).

Each parser turns one agency feed into `FeedItem`s. The notice text is built only from the feed's own
fields plus short field labels, so every evidence quote the model later returns still points at agency data.
Code decides which items are worth sending to the AI (`FeedItem.eligible`).
"""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geometry import in_bangkok
from .preprocess import THAI_DIGITS, THAI_MONTHS, html_to_text, parse_thai_dates
from .understand import BKK

ROAD_WORDS = ("ปิด", "ก่อสร้าง", "ซ่อม", "เบี่ยง", "งดใช้", "น้ำท่วม", "ทรุด", "closed", "construction")
LONGDO_MIN_HOURS = 3

MEA_PROVINCE = "กรุงเทพมหานคร"
_MONTH_ABBR = {num: name for name, num in THAI_MONTHS.items() if "." in name}


@dataclass(frozen=True)
class FeedItem:
    source: str
    key: str
    title: str
    text: str
    url: str | None
    start: datetime | None
    end: datetime | None
    in_bangkok: bool
    relevant: bool = True

    def eligible(self, now: datetime) -> bool:
        return self.in_bangkok and self.relevant and (self.end is None or self.end > now)


# ---------- helpers ----------

_TIME_RE = re.compile(r"(?<![\d])(\d{1,2})\s*[:.]\s*(\d{2})(?![\d])")
_MONTH_RE = re.compile("|".join(re.escape(k) for k in sorted(THAI_MONTHS, key=len, reverse=True)))
_YEAR_AFTER_MONTH = re.compile(r"^\s*(?:พ\.ศ\.|ค\.ศ\.)?\s*\d{2,4}")


def _short_hash(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _time_of(s: str) -> tuple[int, int] | None:
    m = _TIME_RE.search((s or "").translate(THAI_DIGITS))
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh > 23 or mm > 59:
        return None
    return hh, mm


def _strip_dates(s: str) -> str:
    """The part of a string after its date, so a year like 2569 is never read as a time."""
    m = _MONTH_RE.search(s)
    if m is None:
        return s
    return _YEAR_AFTER_MONTH.sub("", s[m.end():])


def thai_datetime(s: str, at: str | None = None) -> datetime | None:
    """'28 พ.ย. 2569 20:30' → datetime in Bangkok. `at` ('09:00น.') supplies the time when the date has none."""
    text = (s or "").translate(THAI_DIGITS)
    days = parse_thai_dates(text)
    if not days:
        return None
    d = days[0]
    hm = _time_of(_strip_dates(text)) or (_time_of(at) if at else None) or (0, 0)
    return datetime(d.year, d.month, d.day, hm[0], hm[1], tzinfo=BKK)


def _thai_format(dt: datetime) -> str:
    local = dt.astimezone(BKK)
    return f"{local.day} {_MONTH_ABBR[local.month]} {local.year + 543} {local:%H:%M}"


def _float(v) -> float | None:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _field(row: dict, name: str) -> str:
    v = row.get(name)
    return " ".join(str(v).split()) if v is not None else ""


# ---------- MWA (GIS 1125) ----------

def mwa_url(base: str, now: datetime) -> str:
    return f"{base}?finish_param={(now + timedelta(days=7)):%Y-%m-%d}"


def parse_mwa(raw: str) -> list[FeedItem]:
    """MWA GIS 1125 job list. The endpoint prints PHP notices before the JSON array."""
    i = (raw or "").find("[")
    if i < 0:
        raise ValueError("MWA feed has no JSON array")
    rows = json.loads(raw[i:])
    if not isinstance(rows, list):
        raise ValueError("MWA feed is not a list")
    items: list[FeedItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        startdate, finishdate = _field(row, "startdate"), _field(row, "finishdate")
        branch, reason = _field(row, "impactbranch"), _field(row, "reason")
        impact, place, pipe = _field(row, "impactarea"), _field(row, "areaname"), _field(row, "pipesize")
        lines = ["การประปานครหลวง (ระบบแจ้งงานซ่อมท่อ GIS 1125)"]
        head = " · ".join(x for x in (f"สาขา{branch}" if branch else "", f"สาเหตุ: {reason}" if reason else "") if x)
        if head:
            lines.append(head)
        if startdate or finishdate:
            lines.append(f"ช่วงเวลา: {startdate} ถึง {finishdate}".strip())
        if impact:
            lines.append(f"พื้นที่ได้รับผลกระทบ: {impact}")
        if place:
            lines.append(f"จุดปฏิบัติงาน: {place}")
        if pipe:
            lines.append(f"ท่อขนาด {pipe} มม.")
        lat, lng = _float(row.get("latitude")), _float(row.get("longtitude"))
        items.append(FeedItem(
            source="mwa", key=_short_hash(startdate, place, impact), title=place or impact or "งานซ่อมท่อประปา",
            text="\n".join(lines), url=None, start=thai_datetime(startdate), end=thai_datetime(finishdate),
            in_bangkok=lat is not None and lng is not None and in_bangkok(lng, lat),
        ))
    return items


# ---------- MEA (planned outages, HTML table) ----------

_MEA_ROW = re.compile(r"<tr[^>]*class=\"[^\"]*pwot_date-list[^\"]*\"[^>]*>(.*?)</tr\s*>", re.IGNORECASE | re.DOTALL)
_TD = re.compile(r"<td\b[^>]*>(.*?)</td\s*>", re.IGNORECASE | re.DOTALL)
_SMALL = re.compile(r"<div[^>]*class=\"[^\"]*small[^\"]*\"[^>]*>(.*?)</div\s*>", re.IGNORECASE | re.DOTALL)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _cell(html: str) -> tuple[str, str]:
    """(main text, text of the `small` div) of one table cell."""
    m = _SMALL.search(html)
    small = html_to_text(m.group(1)) if m else ""
    main = html_to_text(_SMALL.sub(" ", html))
    return " ".join(main.split()), " ".join(small.split())


def _span(s: str) -> tuple[str, str]:
    parts = [p.strip() for p in re.split(r"\s+-\s+|\s*[–—]\s*", s, maxsplit=1)]
    return (parts[0], parts[1] if len(parts) > 1 else parts[0])


def parse_mea(page: str) -> list[FeedItem]:
    """MEA planned power cuts: a two-column table (date + time, place + province). No API, so a layout change yields []."""
    html = _COMMENT.sub(" ", page or "")
    items: list[FeedItem] = []
    for row in _MEA_ROW.findall(html):
        cells = _TD.findall(row)
        if len(cells) < 2:
            continue
        dates, times = _cell(cells[0])
        place, province = _cell(cells[1])
        if not dates or not place:
            continue
        d1, d2 = _span(dates)
        t1, t2 = _span(times) if times else ("", "")
        start, end = thai_datetime(d1, t1 or None), thai_datetime(d2, t2 or None)
        if start is not None and end is not None and not t2:
            end = end + timedelta(days=1)  # date only: the outage may last the whole day
        when = f"{dates} {times}".strip()
        text = "\n".join([
            "การไฟฟ้านครหลวง ประกาศดับไฟเพื่อปฏิบัติงาน",
            f"วัน/เวลา: {when}",
            f"จุด/บริเวณ: {place} {province}".strip(),
        ])
        items.append(FeedItem(
            source="mea", key=_short_hash(dates, times, place), title=place, text=text, url=None,
            start=start, end=end, in_bangkok=MEA_PROVINCE in province,
        ))
    return items


# ---------- Longdo Traffic ----------

def _longdo_time(v) -> datetime | None:
    try:
        return datetime.strptime(str(v).strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=BKK)
    except (TypeError, ValueError):
        return None


def parse_longdo(payload: list[dict]) -> list[FeedItem]:
    """Longdo Traffic events. Only long or road-closure events are worth a calendar entry."""
    if not isinstance(payload, list):
        raise ValueError("Longdo feed is not a list")
    items: list[FeedItem] = []
    for ev in payload:
        if not isinstance(ev, dict):
            continue
        eid = _field(ev, "eid")
        if not eid:
            continue
        title, desc = _field(ev, "title"), _field(ev, "description")
        start, end = _longdo_time(ev.get("start")), _longdo_time(ev.get("stop"))
        lat, lng = _float(ev.get("latitude")), _float(ev.get("longitude"))
        long_enough = start is not None and end is not None and end - start >= timedelta(hours=LONGDO_MIN_HOURS)
        closure = any(w in title.lower() for w in ROAD_WORDS)
        lines = [f"Longdo Traffic: {title}"]
        if desc and desc != title:
            lines.append(f"รายละเอียด: {desc}")
        if start or end:
            lines.append(f"ช่วงเวลา: {_thai_format(start) if start else '-'} ถึง {_thai_format(end) if end else '-'}")
        items.append(FeedItem(
            source="longdo", key=eid, title=title, text="\n".join(lines),
            url=f"https://traffic.longdo.com/event/{eid}", start=start, end=end,
            in_bangkok=lat is not None and lng is not None and in_bangkok(lng, lat),
            relevant=long_enough or closure,
        ))
    return items
