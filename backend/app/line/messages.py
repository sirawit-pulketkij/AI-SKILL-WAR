"""LINE message builders. Pure functions so every wording rule is testable.

Rules (docs/line/line-group.md § E): large type (xl and up), an icon always paired with a word, meaning never carried
by colour alone, open with the elder's call name, spoken Thai times ("เช้า 9 โมง ถึง เย็น 5 โมง"), agency names in
full words ("การประปา", "การไฟฟ้า"), and no links of any kind.
"""
import re
from datetime import date, datetime, timedelta

from ..pipeline.understand import BKK

DAYS_TH = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"]
MONTHS_TH = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
             "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"]

# icon + the word that says the same thing
WHAT = {
    "water": ("💧", "น้ำประปาไม่ไหล"),
    "power": ("⚡", "ไฟฟ้าดับ"),
    "road": ("🚧", "ปิดถนน"),
    "pm25": ("😷", "ฝุ่นควันสูง"),
    "other": ("📢", "มีประกาศ"),
}
EFFECT_WHAT = {"low_pressure": "น้ำประปาไหลอ่อน", "lane_closed": "ปิดช่องจราจร", "traffic": "รถติดหนัก"}
AGENCY = {"water": "การประปา", "power": "การไฟฟ้า", "road": "กรุงเทพมหานคร", "pm25": "กรุงเทพมหานคร", "other": ""}

_ABBR = [
    (r"การประปานครหลวง|การประปาส่วนภูมิภาค|กปน\.?|กปภ\.?|\bMWA\b", "การประปา"),
    (r"การไฟฟ้านครหลวง|การไฟฟ้าส่วนภูมิภาค|กฟน\.?|กฟภ\.?|\bMEA\b|\bPEA\b", "การไฟฟ้า"),
    (r"กทม\.?|\bBMA\b", "กรุงเทพมหานคร"),
    (r"คพ\.|กรมควบคุมมลพิษ|\bPCD\b", "กรมควบคุมมลพิษ"),
]
_URL = re.compile(r"(https?://|www\.)\S+|\b[\w.-]+\.(com|co\.th|or\.th|go\.th|net|org|th)(/\S*)?\b", re.I)


def plain(text: str) -> str:
    """Agency names in full words and every link removed."""
    out = text or ""
    for pat, word in _ABBR:
        out = re.sub(pat, word, out)
    out = _URL.sub("", out)
    return re.sub(r"\s{2,}", " ", out).strip()


def _local(t: datetime) -> datetime:
    return t.astimezone(BKK) if t.tzinfo else t.replace(tzinfo=BKK)


def spoken_time(t: datetime) -> str:
    """09:00 → เช้า 9 โมง, 13:30 → บ่ายโมงครึ่ง, 17:00 → เย็น 5 โมง, 20:00 → 2 ทุ่ม, 02:00 → ตี 2."""
    t = _local(t)
    h, m = t.hour, t.minute
    half = m == 30
    if h == 0:
        base = "เที่ยงคืน"
    elif h <= 5:
        base = f"ตี {h}"
    elif h <= 11:
        base = f"เช้า {h} โมง"
    elif h == 12:
        base = "เที่ยงวัน" if m == 0 else "เที่ยง"
    elif h == 13:
        base = "บ่ายโมง"
    elif h <= 15:
        base = f"บ่าย {h - 12} โมง"
    elif h <= 18:
        base = f"เย็น {h - 12} โมง"
    else:
        base = f"{h - 18} ทุ่ม"
    if m == 0:
        return base
    return f"{base}ครึ่ง" if half else f"{base} {m} นาที"


def spoken_day(d: date, today: date) -> str:
    if d == today:
        return "วันนี้"
    if d == today + timedelta(days=1):
        return "พรุ่งนี้"
    return f"วัน{DAYS_TH[d.weekday()]}ที่ {d.day} {MONTHS_TH[d.month - 1]}"


def spoken_window(start: datetime, end: datetime, all_day: bool, today: date) -> str:
    """'พรุ่งนี้ เช้า 9 โมง ถึง เย็น 5 โมง' · 'วันนี้ ทั้งวัน' · across days: 'วันนี้ 2 ทุ่ม ถึง พรุ่งนี้ ตี 4'."""
    s, e = _local(start), _local(end)
    day = spoken_day(s.date(), today)
    if all_day:
        last = (e - timedelta(minutes=1)).date()
        return f"{day} ทั้งวัน" if last <= s.date() else f"{day} ถึง {spoken_day(last, today)} ทั้งวัน"
    if e.date() == s.date() or (e.date() == s.date() + timedelta(days=1) and e.hour == 0 and e.minute == 0):
        return f"{day} {spoken_time(s)} ถึง {spoken_time(e)}"
    return f"{day} {spoken_time(s)} ถึง {spoken_day(e.date(), today)} {spoken_time(e)}"


def call_name(name: str | None) -> str:
    return (name or "").strip() or "ทุกคนในบ้าน"


def what(category: str, effect: str | None = None) -> tuple[str, str]:
    icon, word = WHAT.get(category, WHAT["other"])
    return icon, EFFECT_WHAT.get(effect or "", word)


def _text(text: str, size: str = "xl", **kw) -> dict:
    return {"type": "text", "text": text, "size": size, "wrap": True, **kw}


def _windows(payload: dict) -> list[tuple[datetime, datetime, bool]]:
    return [(datetime.fromisoformat(w["start"]), datetime.fromisoformat(w["end"]), bool(w.get("all_day")))
            for w in payload.get("windows", [])]


def _buttons(alert_id: str) -> dict:
    return {
        "type": "box", "layout": "vertical", "spacing": "md",
        "contents": [
            {"type": "button", "style": "primary", "color": "#17140f", "height": "md",
             "action": {"type": "postback", "label": "✅ รับทราบแล้ว", "data": f"ack:{alert_id}", "displayText": "รับทราบแล้ว"}},
            {"type": "button", "style": "secondary", "height": "md",
             "action": {"type": "postback", "label": "🙋 ขอให้ลูกหลานช่วย", "data": f"help:{alert_id}", "displayText": "ขอให้ช่วย"}},
        ],
    }


def _urgent_line(payload: dict) -> list[dict]:
    if payload.get("urgent") or payload.get("level") == "high":
        return [_text("❗ เรื่องสำคัญ ต้องเตรียมตัว", "xl", weight="bold", color="#a8141b")]
    return []


def first_message(payload: dict, alert_id: str, elder_name: str | None, now: datetime) -> dict:
    """The full message, usually the night before: what, when, what to do, who said so."""
    today = _local(now).date()
    icon, word = what(payload.get("category", "other"), payload.get("effect"))
    who = call_name(elder_name)
    wins = _windows(payload)
    when = [spoken_window(s, e, a, today) for s, e, a in wins[:3]]
    actions = [plain(a) for a in payload.get("actions", [])][:3]
    agency = AGENCY.get(payload.get("category", "other"), "")

    body: list[dict] = [
        _text(f"ถึง{who}", "xl", weight="bold"),
        _text(f"{icon} {word}", "xxl", weight="bold"),
        *_urgent_line(payload),
        *[_text(f"🕘 {w}", "xl") for w in when],
    ]
    if actions:
        body += [{"type": "separator", "margin": "lg"}, _text("📝 ต้องเตรียม", "xl", weight="bold", margin="lg")]
        body += [_text(f"• {a}", "xl") for a in actions]
    if agency:
        body.append(_text(f"ข้อมูลจาก{agency}", "lg", color="#48423b", margin="lg"))

    alt = f"{who} {word} " + (when[0] if when else "") + (f" ต้องเตรียม: {actions[0]}" if actions else "")
    return {
        "type": "flex", "altText": alt[:390],
        "contents": {
            "type": "bubble", "size": "giga",
            "body": {"type": "box", "layout": "vertical", "spacing": "md", "contents": body},
            "footer": _buttons(alert_id),
        },
    }


def morning_message(payload: dict, alert_id: str, elder_name: str | None, now: datetime) -> dict:
    """The short morning-of reminder: what and when today, plus the single most important action."""
    today = _local(now).date()
    icon, word = what(payload.get("category", "other"), payload.get("effect"))
    who = call_name(elder_name)
    wins = [w for w in _windows(payload) if _local(w[1]) > _local(now)] or _windows(payload)
    when = spoken_window(*wins[0], today) if wins else ""
    actions = [plain(a) for a in payload.get("actions", [])][:1]
    body = [
        _text(f"ถึง{who}", "xl", weight="bold"),
        _text(f"{icon} เตือนอีกครั้ง {word}", "xxl", weight="bold"),
        *([_text(f"🕘 {when}", "xl")] if when else []),
        *[_text(f"📝 {a}", "xl") for a in actions],
    ]
    alt = f"{who} เตือนอีกครั้ง {word} {when}"
    return {
        "type": "flex", "altText": alt[:390],
        "contents": {
            "type": "bubble", "size": "giga",
            "body": {"type": "box", "layout": "vertical", "spacing": "md", "contents": body},
            "footer": _buttons(alert_id),
        },
    }


def alert_message(kind: str, payload: dict, alert_id: str, elder_name: str | None, now: datetime) -> dict:
    build = morning_message if kind.startswith("morning:") else first_message
    return build(payload, alert_id, elder_name, now)


# ---------- replies (plain text) ----------

def text(t: str) -> dict:
    return {"type": "text", "text": t}


JOIN_TEXT = "สวัสดีครับ 🙏 พิมพ์ เชื่อมบ้าน ตามด้วยรหัสจากหน้าเว็บ เช่น เชื่อมบ้าน 123456"
NOT_GROUP_TEXT = "บัญชีนี้ส่งแจ้งเตือนในกลุ่ม LINE ครอบครัว เชิญบัญชีนี้เข้ากลุ่มแล้วพิมพ์ เชื่อมบ้าน ตามด้วยรหัสจากหน้าเว็บ"
BAD_CODE_TEXT = "ขออภัยครับ รหัสนี้ใช้ไม่ได้หรือหมดอายุแล้ว 🙏 ขอรหัสใหม่จากหน้าเว็บของบ้าน แล้วพิมพ์ เชื่อมบ้าน ตามด้วยรหัสอีกครั้ง"
SLOW_DOWN_TEXT = "ลองรหัสหลายครั้งเกินไป 🙏 รอสักครู่แล้วขอรหัสใหม่จากหน้าเว็บ"


def linked_text(household_name: str, reminder_time: str) -> str:
    hh, mm = (reminder_time or "20:00").split(":")
    at = spoken_time(datetime(2000, 1, 1, int(hh), int(mm), tzinfo=BKK))
    return (f"✅ เชื่อมกลุ่มนี้กับ {household_name} แล้ว\n"
            f"ถ้ามีประกาศน้ำไม่ไหล ไฟดับ หรือปิดถนนที่กระทบบ้าน จะแจ้งในกลุ่มนี้คืนก่อนวันเกิดเหตุ ตอน {at}")


def ack_text(name: str | None) -> str:
    return f"✅ {(name or 'มีคน').strip()} รับทราบแล้ว"


def help_text(name: str | None) -> str:
    return f"🙋 {(name or 'มีคน').strip()} ขอให้ช่วย ลูกหลานช่วยโทรหาหรือแวะไปดูด้วยนะครับ"
