from datetime import datetime

from app.calendar.google import event_id
from app.calendar.ics import to_ics
from app.calendar.plan import events_for
from app.llm.fake import FakeProvider
from app.llm.router import LLMRouter
from app.models import AreaOut, Impact, NoticeRecord, NoticeStructured, TimeWindow
from app.pipeline.advise import advise, computed_hints, must_cover
from app.pipeline.understand import BKK

from .conftest import make_household

W = [TimeWindow(start=datetime(2026, 12, 3, 8, 30, tzinfo=BKK), end=datetime(2026, 12, 3, 15, 30, tzinfo=BKK))]
POWER = NoticeStructured(agency="กฟน.", category="power", effect="power_off", title="ไฟดับ บางนา-ตราด ซ.10–18", reason="ปรับปรุงระบบ",
                         windows=W, areas=[AreaOut(kind="soi_range", road="บางนา-ตราด", soi_from=10, soi_to=18, evidence="x")])
NOW = datetime(2026, 11, 29, 16, 0, tzinfo=BKK)


def _plan(actions):
    return {"headline": "คืนนี้ชาร์จเครื่องสำรอง", "summary": "ไฟดับพฤหัส 08:30–15:30", "actions": actions}


A_GENERAL = {"title": "ชาร์จพาวเวอร์แบงก์", "detail": "ชาร์จให้เต็ม", "anchor": "night_before", "offset_minutes": 0,
             "addresses": ["household", "unicorn"], "priority": "important"}
A_OXYGEN = {"title": "เตรียมออกซิเจนสำรอง", "detail": "ถังสำรอง 1 ถัง", "anchor": "before_start", "offset_minutes": -60,
            "addresses": ["oxygen_concentrator"], "priority": "critical"}


def test_hints_are_computed_by_code():
    h = make_household(needs=["oxygen_concentrator"])
    assert computed_hints(POWER, h)["backup_power_hours_needed"] == 8
    assert must_cover(POWER, h) == ["oxygen_concentrator"]


async def test_missing_critical_need_triggers_one_repair():
    fake = FakeProvider()
    fake.queue("PlanOut", _plan([A_GENERAL]))
    fake.queue("PlanOut", _plan([A_GENERAL, A_OXYGEN]))
    h = make_household(road="บางนา-ตราด", soi_number=14, needs=["oxygen_concentrator"])
    imp = Impact(household_id=h.id, level="high", confidence=0.9, reasons=["r"], urgent=True)
    plan, provider, meta = await advise(LLMRouter(fake, None, 5), POWER, imp, h, NOW)
    assert plan.coverage_repaired and meta["first_missing"] == ["oxygen_concentrator"] and meta["still_missing"] == []
    assert any("unicorn" in d for d in plan.dropped)
    times = {a.title: a.at for a in plan.actions}
    assert times["เตรียมออกซิเจนสำรอง"] == datetime(2026, 12, 3, 7, 30, tzinfo=BKK)
    assert times["ชาร์จพาวเวอร์แบงก์"] == datetime(2026, 12, 2, 20, 0, tzinfo=BKK)


async def test_calendar_events_and_ics():
    fake = FakeProvider()
    fake.queue("PlanOut", _plan([A_OXYGEN]))
    h = make_household(needs=["oxygen_concentrator"])
    imp = Impact(household_id=h.id, level="high", confidence=0.9, reasons=["บ้านอยู่ในช่วงซอย"], urgent=True)
    plan, _, _ = await advise(LLMRouter(fake, None, 5), POWER, imp, h, NOW)
    rec = NoticeRecord(id="n1", raw_text="ประกาศ", status="done", created_at=NOW, structured=POWER, impacts=[imp], plans=[plan])
    events = events_for(rec, h, imp, plan)
    assert len(events) == 1  # actions go into the banner description, not separate events
    banner = events[0]
    assert banner.all_day and banner.reminder_minutes == 240  # 20:00 the night before
    assert "ก่อนเกิดเหตุ:" in banner.description and "เตรียมออกซิเจนสำรอง (สำคัญมาก)" in banner.description
    assert banner.actions[0]["title"] == "เตรียมออกซิเจนสำรอง"
    ics = to_ics(events)
    assert "TRANSP:TRANSPARENT" in ics and "TRIGGER:-PT240M" in ics and ics.count("BEGIN:VEVENT") == 1
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))


def test_low_impact_is_silent_banner_only():
    h = make_household()
    imp = Impact(household_id=h.id, level="low", confidence=0.4, reasons=["เขตเดียวกัน"])
    from app.models import HouseholdPlan
    plan = HouseholdPlan(household_id=h.id, headline="อาจกระทบ", summary="", actions=[])
    rec = NoticeRecord(id="n1", raw_text="x", status="done", created_at=NOW, structured=POWER, impacts=[imp], plans=[plan])
    events = events_for(rec, h, imp, plan)
    assert len(events) == 1 and events[0].reminder_minutes is None


def test_google_event_id_charset():
    eid = event_id("n1:h1:banner:2026-12-03")
    assert set(eid) <= set("0123456789abcdefghijklmnopqrstuv") and 5 <= len(eid) <= 1024
