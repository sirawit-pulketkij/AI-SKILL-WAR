"""Households that sign up (or edit) after a notice was processed still get matched against it."""

from datetime import datetime, timedelta

from app.llm.fake import FakeProvider
from app.models import AreaOut, NoticeRecord, NoticeStructured, TimeWindow, TraceStep
from app.pipeline import airquality as aq
from app.pipeline.orchestrator import backfill_household
from app.pipeline.understand import BKK

from .conftest import make_household
from .test_pipeline import _state

NOW = datetime(2026, 11, 29, 16, 0, tzinfo=BKK)
PLAN = {"headline": "คืนนี้รองน้ำ", "summary": "น้ำไม่ไหลพรุ่งนี้", "actions": [
    {"title": "ต้มน้ำชงนม", "detail": "2 ลิตร", "anchor": "night_before", "offset_minutes": 0, "addresses": ["infant"], "priority": "critical"}]}


def _water(nid: str, start: datetime) -> NoticeRecord:
    s = NoticeStructured(agency="กปน.", category="water", effect="no_water", title="น้ำไม่ไหล ลาดพร้าว", reason=None,
                         windows=[TimeWindow(start=start, end=start + timedelta(hours=8))],
                         areas=[AreaOut(kind="soi_range", road="ลาดพร้าว", soi_from=101, soi_to=130, side="both", evidence="x")])
    return NoticeRecord(id=nid, raw_text="x", status="done", created_at=NOW, structured=s, impacts=[], plans=[], trace=[])


async def test_new_household_gets_plan_for_current_notice_but_not_expired(tmp_path):
    fake = FakeProvider()
    fake.queue("PlanOut", PLAN)
    st = _state(tmp_path, fake)
    st.db.save_notice(_water("current", NOW + timedelta(days=2)))
    st.db.save_notice(_water("expired", NOW - timedelta(days=2)))
    st.db.save_household(make_household(id="late"))
    summary = await backfill_household(st, "late", NOW)
    assert summary == [{"notice_id": "current", "level": "high", "planned": True}]
    current = st.db.get_notice("current")
    assert current.plans[0].household_id == "late" and current.trace[-1].key == "backfill"
    assert st.db.get_notice("expired").plans == []
    assert fake.calls == ["PlanOut"]


async def test_editing_household_out_of_range_removes_old_plan(tmp_path):
    fake = FakeProvider()
    fake.queue("PlanOut", PLAN)
    st = _state(tmp_path, fake)
    st.db.save_notice(_water("current", NOW + timedelta(days=2)))
    st.db.save_household(make_household(id="mover"))
    await backfill_household(st, "mover", NOW)
    st.db.save_household(make_household(id="mover", road="สุขุมวิท", soi_number=11, lat=13.74, lng=100.55, district="วัฒนา"))
    summary = await backfill_household(st, "mover", NOW)
    n = st.db.get_notice("current")
    assert summary[0]["level"] == "none" and n.plans == []
    assert [i.level for i in n.impacts if i.household_id == "mover"] == ["none"]
    assert fake.calls == ["PlanOut"]  # no LLM call when the household is no longer affected


async def test_live_air_quality_notice_is_matched_from_saved_station_readings(tmp_path):
    fake = FakeProvider()
    fake.queue("PlanOut", {"headline": "ลดกิจกรรมกลางแจ้ง", "summary": "ฝุ่นสูง", "actions": [
        {"title": "ใส่หน้ากาก N95", "detail": "", "anchor": "at_start", "offset_minutes": 0, "addresses": ["asthma_allergy"], "priority": "critical"}]})
    st = _state(tmp_path, fake)
    reading = aq.Reading("a", "สถานีใกล้บ้าน", "เขตวังทองหลาง, กรุงเทพฯ", 13.7815, 100.6190, 80.0, NOW)
    s = NoticeStructured(agency="Air4Thai", category="pm25", effect="air_quality", title="ฝุ่น", reason=None,
                         windows=[TimeWindow(start=NOW, end=NOW + timedelta(hours=24))], areas=[], pm25_value=80)
    st.db.save_notice(NoticeRecord(id="aq-1", raw_text="x", status="done", created_at=NOW, structured=s, trace=[
        TraceStep(key="fetch", title="ดึง", started_at=NOW, data=[aq.readings_to_data(reading)])]))
    st.db.save_household(make_household(id="asthma", needs=["asthma_allergy"]))
    summary = await backfill_household(st, "asthma", NOW)
    assert summary == [{"notice_id": "aq-1", "level": "high", "planned": True}]
    assert "สถานีใกล้บ้าน" in st.db.get_notice("aq-1").impacts[0].reasons[0]
