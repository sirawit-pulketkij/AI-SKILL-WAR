"""RFC 5545 output. Timed events in UTC so no VTIMEZONE block is needed."""

from datetime import date, datetime, timezone

from ..models import CalendarEvent


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, cur = [], b""
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode())
            cur = b""
        cur += b
    out.append(cur.decode())
    return "\r\n ".join(out)


def _dt(v: date | datetime) -> str:
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return v.strftime("%Y%m%d")


def to_ics(events: list[CalendarEvent], calendar_name: str = "ปฏิทินเมือง") -> str:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Bangkok City Calendar//TH", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc(calendar_name)}", "X-WR-TIMEZONE:Asia/Bangkok",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H",
    ]
    for e in events:
        lines += ["BEGIN:VEVENT", f"UID:{e.key}@citycalendar", f"DTSTAMP:{now}"]
        if e.all_day:
            lines += [f"DTSTART;VALUE=DATE:{_dt(e.start)}", f"DTEND;VALUE=DATE:{_dt(e.end)}"]
        else:
            lines += [f"DTSTART:{_dt(e.start)}", f"DTEND:{_dt(e.end)}"]
        lines += [f"SUMMARY:{_esc(e.title)}", f"DESCRIPTION:{_esc(e.description)}",
                  "TRANSP:TRANSPARENT" if e.transparent else "TRANSP:OPAQUE", "X-MICROSOFT-CDO-BUSYSTATUS:FREE"]
        if e.reminder_minutes is not None:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(e.title)}",
                      f"TRIGGER:-PT{e.reminder_minutes}M", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
