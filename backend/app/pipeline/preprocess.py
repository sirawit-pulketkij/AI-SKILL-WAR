"""Pure-code text cleaning and Thai date/time parsing.

The model and the guard both work on the output of `clean_text`, so evidence quotes can be checked
against exactly the text the model saw.
"""

import html
import io
import re
from datetime import date

THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")

THAI_MONTHS = {
    "มกราคม": 1, "ม.ค.": 1,
    "กุมภาพันธ์": 2, "ก.พ.": 2,
    "มีนาคม": 3, "มี.ค.": 3,
    "เมษายน": 4, "เม.ย.": 4,
    "พฤษภาคม": 5, "พ.ค.": 5,
    "มิถุนายน": 6, "มิ.ย.": 6,
    "กรกฎาคม": 7, "ก.ค.": 7,
    "สิงหาคม": 8, "ส.ค.": 8,
    "กันยายน": 9, "ก.ย.": 9,
    "ตุลาคม": 10, "ต.ค.": 10,
    "พฤศจิกายน": 11, "พ.ย.": 11,
    "ธันวาคม": 12, "ธ.ค.": 12,
}

MAX_CHARS = 6000

# ---------- HTML / PDF ----------

_DROP_BLOCKS = re.compile(
    r"<(script|style|noscript|svg|nav|footer|header)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL
)
_COMMENTS = re.compile(r"<!--.*?-->", re.DOTALL)
_LINE_BREAKS = re.compile(r"<br\s*/?>|</(?:p|div|li|h[1-6]|tr|table|ul|ol|section|article)\s*>", re.IGNORECASE)
_CELL_ENDS = re.compile(r"</t[dh]\s*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_LOOKS_LIKE_HTML = re.compile(r"<\s*(?:/?[a-zA-Z][a-zA-Z0-9]*\b[^>]*|!--.*?--)>", re.DOTALL)


def html_to_text(raw: str) -> str:
    s = _COMMENTS.sub(" ", raw)
    s = _DROP_BLOCKS.sub(" ", s)
    s = _LINE_BREAKS.sub("\n", s)
    s = _CELL_ENDS.sub(" ", s)
    s = _TAGS.sub("", s)
    return html.unescape(s)


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


# ---------- cleaning ----------

_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d]")
# PDF extraction often puts a space before Thai above/below vowels and tone marks ("น ้ำ").
_SPLIT_THAI_MARK = re.compile("[ \t]+(?=[\u0e31\u0e33-\u0e3a\u0e47-\u0e4e])")
_SPACES = re.compile(r"[ \t\f\v\u00a0\u2000-\u200a\u202f\u205f\u3000]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def clean_text(raw: str) -> str:
    s = raw or ""
    if _LOOKS_LIKE_HTML.search(s):
        s = html_to_text(s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.translate(THAI_DIGITS)
    s = _ZERO_WIDTH.sub("", s)
    s = s.replace("\u00a0", " ")
    s = _DASHES.sub("-", s)
    s = s.replace("\u0e4d\u0e32", "\u0e33")  # nikhahit + sara aa -> sara am
    s = _SPLIT_THAI_MARK.sub("", s)
    s = _SPACES.sub(" ", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = _BLANK_LINES.sub("\n\n", s).strip()
    return s[:MAX_CHARS]


# ---------- dates ----------

def to_gregorian_year(y: int) -> int:
    if y < 100:
        y += 2500
    if y > 2400:
        y -= 543
    return y


_MONTH_ALT = "|".join(re.escape(m) for m in sorted(THAI_MONTHS, key=len, reverse=True))
_DATE_RE = re.compile(
    r"(?<![\d.:])(?:(\d{1,2})\s*-\s*)?(\d{1,2})\s*(" + _MONTH_ALT + r")\s*"
    r"(?:(?:พ\.ศ\.|ค\.ศ\.)\s*)?(?:(\d{4}|\d{2})(?![\d.:]))?"
)


def parse_thai_dates(text: str, default_year: int | None = None) -> list[date]:
    """Thai dates in order of appearance, as Gregorian dates. "2-3 ธ.ค." gives both days."""
    s = (text or "").translate(THAI_DIGITS)
    s = _DASHES.sub("-", s)
    found: list[date] = []
    for m in _DATE_RE.finditer(s):
        first, day, month_name, year = m.groups()
        month = THAI_MONTHS[month_name]
        if year:
            y = to_gregorian_year(int(year))
        elif default_year is not None:
            y = default_year
        else:
            continue
        days = [int(day)]
        if first is not None and int(first) < int(day):
            days = list(range(int(first), int(day) + 1))
        for d in days:
            try:
                value = date(y, month, d)
            except ValueError:
                continue
            if value not in found:
                found.append(value)
    return found


# ---------- times ----------

_TIME_RANGE_RE = re.compile(
    r"(?<![\d.:])(\d{1,2})\s*[.:]\s*(\d{2})\s*(?:น\.)?\s*(?:-|ถึงเวลา|ถึง)\s*(?:เวลา\s*)?"
    r"(\d{1,2})\s*[.:]\s*(\d{2})(?![\d])"
)


def parse_time_range(text: str) -> tuple[str, str] | None:
    s = (text or "").translate(THAI_DIGITS)
    s = _DASHES.sub("-", s)
    for m in _TIME_RANGE_RE.finditer(s):
        h1, m1, h2, m2 = (int(g) for g in m.groups())
        if h1 > 23 or h2 > 24 or m1 > 59 or m2 > 59:
            continue
        if h2 == 24:
            h2, m2 = 23, 59
        return f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}"
    return None


# ---------- evidence ----------

_QUOTES = re.compile("[\"'`\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f\u00ab\u00bb\u2039\u203a]")
_DOTS = re.compile("[\u2024\uff0e\u2027\u00b7]")


def normalize_for_match(s: str) -> str:
    """Loose form for evidence checks: no spaces, Thai digits, unified dashes and dots."""
    s = (s or "").translate(THAI_DIGITS)
    s = _ZERO_WIDTH.sub("", s)
    s = _DASHES.sub("-", s)
    s = _DOTS.sub(".", s)
    s = s.replace("\u0e4d\u0e32", "\u0e33")
    s = _QUOTES.sub("", s)
    s = re.sub(r"\s+", "", s)
    return s.lower()


def evidence_in_text(evidence: str, text: str) -> bool:
    e = normalize_for_match(evidence)
    return bool(e) and e in normalize_for_match(text)
