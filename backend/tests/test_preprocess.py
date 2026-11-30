from datetime import date

from app.pipeline.preprocess import clean_text, evidence_in_text, parse_thai_dates, parse_time_range


def test_clean_text_strips_html_and_thai_digits():
    raw = "<html><script>x()</script><p>วันที่ ๒ ธันวาคม ๒๕๖๙</p><p>เวลา ๐๙.๐๐ – ๑๗.๐๐ น.</p></html>"
    out = clean_text(raw)
    assert "script" not in out and "x()" not in out
    assert "2 ธันวาคม 2569" in out
    assert "09.00 - 17.00" in out


def test_parse_thai_dates_converts_buddhist_year():
    assert parse_thai_dates("วันพุธที่ 2 ธันวาคม 2569") == [date(2026, 12, 2)]
    assert parse_thai_dates("3 ธ.ค. 69") == [date(2026, 12, 3)]
    assert parse_thai_dates("5 ธันวาคม", default_year=2026) == [date(2026, 12, 5)]


def test_parse_time_range():
    assert parse_time_range("เวลา 08.30 - 15.30 น.") == ("08:30", "15:30")
    assert parse_time_range("เวลา 22.00 น. ถึง 04.00") == ("22:00", "04:00")
    assert parse_time_range("ไม่มีเวลา") is None


def test_evidence_matching_ignores_spacing_and_digits():
    text = "ถนนลาดพร้าว ตั้งแต่ซอยลาดพร้าว ๑๐๑ ถึงซอยลาดพร้าว ๑๓๐"
    assert evidence_in_text("ซอยลาดพร้าว 101 ถึง ซอยลาดพร้าว 130", text)
    assert not evidence_in_text("ซอยลาดพร้าว 1 ถึง 99", text)
