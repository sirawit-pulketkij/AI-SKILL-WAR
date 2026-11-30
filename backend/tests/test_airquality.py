"""Air4Thai PM2.5: parsing, nearest-station matching, and the end-to-end run with a stubbed feed + fake LLM."""

from datetime import datetime

import pytest

from app.config import Settings
from app.llm.fake import FakeProvider
from app.models import Members
from app.pipeline import airquality as aq
from app.pipeline.understand import BKK

from .conftest import make_household
from .test_pipeline import _state

NOW = datetime(2026, 11, 29, 21, 30, tzinfo=BKK)


def _station(sid, name, lat, lng, value, time="21:00", area="เขตวังทองหลาง, กรุงเทพฯ", date="2026-11-29"):
    return {"stationID": sid, "nameTH": name, "areaTH": area, "lat": str(lat), "long": str(lng),
            "AQILast": {"date": date, "time": time, "PM25": {"aqi": "1", "value": str(value)}}}


PAYLOAD = {"stations": [
    _station("a", "สถานีใกล้บ้าน", 13.7815, 100.6190, 62.0),
    _station("b", "สถานีไกล", 13.6500, 100.4100, 20.0),
    _station("c", "ไม่มีข้อมูล", 13.78, 100.61, -1),
    _station("d", "ข้อมูลเก่า", 13.78, 100.61, 90, time="10:00"),
    _station("e", "กระบี่", 8.05, 98.91, 99, area="ต.ปากน้ำ อ.เมือง, กระบี่"),
    {"stationID": "f", "nameTH": "พัง", "areaTH": "กรุงเทพฯ"},
]}


def test_parse_keeps_only_fresh_valid_bangkok_stations():
    got = {r.station_id for r in aq.parse_readings(PAYLOAD, NOW, 4)}
    assert got == {"a", "b"}


def test_nearest_station_and_threshold():
    readings = aq.parse_readings(PAYLOAD, NOW, 4)
    s = Settings(llm_provider="fake")
    impact, station = aq.match_air_quality(make_household(needs=[], members=Members(adults=2)), readings, s)
    assert station.station_id == "a" and impact.level == "medium" and impact.distance_m < 1000
    low = [r for r in readings if r.station_id == "b"]
    impact, _ = aq.match_air_quality(make_household(lat=13.65, lng=100.41, needs=[]), low, s)
    assert impact.level == "none"  # 20 µg/m³ is under the 37.5 alert line


def test_risk_group_bumps_level_and_far_station_is_ignored():
    readings = aq.parse_readings(PAYLOAD, NOW, 4)
    s = Settings(llm_provider="fake")
    impact, _ = aq.match_air_quality(make_household(needs=["asthma_allergy"]), readings, s)
    assert impact.level == "high" and impact.urgent
    far, st = aq.match_air_quality(make_household(lat=14.5, lng=101.5), readings, s)
    assert far.level == "none" and st is None


async def test_run_creates_plans_only_for_affected(tmp_path, monkeypatch):
    fake = FakeProvider()
    fake.queue("PlanOut", {"headline": "ลดกิจกรรมกลางแจ้งวันนี้", "summary": "ฝุ่นสูงในเขตบ้าน", "actions": [
        {"title": "ใส่หน้ากาก N95", "detail": "เมื่อออกนอกอาคาร", "anchor": "at_start", "offset_minutes": 0,
         "addresses": ["household"], "priority": "important"}]})
    st = _state(tmp_path, fake)
    near = make_household(id="near", needs=[], members=Members(adults=2))
    far = make_household(id="far", lat=13.65, lng=100.41, district="บางขุนเทียน")
    for h in (near, far):
        st.db.save_household(h)

    async def fake_fetch(settings, now):
        return aq.parse_readings(PAYLOAD, NOW, 4)

    monkeypatch.setattr(aq, "fetch_readings", fake_fetch)
    n = aq.new_air_quality_notice(datetime.now(BKK))
    st.db.save_notice(n)
    await aq.run_air_quality(st, n.id)
    done = st.db.get_notice(n.id)
    assert done.status == "done", done.message
    assert [t.key for t in done.trace] == ["fetch", "match", "advise", "calendar"]
    assert {i.household_id: i.level for i in done.impacts} == {"near": "medium", "far": "none"}
    assert [p.household_id for p in done.plans] == ["near"]


async def test_feed_failure_is_honest(tmp_path, monkeypatch):
    import httpx
    st = _state(tmp_path, FakeProvider())

    async def boom(settings, now):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(aq, "fetch_readings", boom)
    n = aq.new_air_quality_notice(datetime.now(BKK))
    st.db.save_notice(n)
    await aq.run_air_quality(st, n.id)
    assert st.db.get_notice(n.id).status == "failed"
    assert st.db.get_notice(n.id).message == aq.FETCH_FAIL


async def test_refresh_same_day_replaces_not_duplicates():
    a = aq.new_air_quality_notice(datetime(2026, 11, 29, 8, 0, tzinfo=BKK))
    b = aq.new_air_quality_notice(datetime(2026, 11, 29, 20, 0, tzinfo=BKK))
    assert a.id == b.id
