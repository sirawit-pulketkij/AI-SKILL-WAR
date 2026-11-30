"""End-to-end pipeline with the scripted fake LLM and a stubbed OSM (no network)."""

from datetime import datetime

from shapely.geometry import LineString

from app.config import Settings
from app.db import Database
from app.llm.fake import FakeProvider
from app.llm.router import LLMRouter
from app.models import NoticeRecord
from app.pipeline.orchestrator import run_notice
from app.pipeline.understand import BKK
from app.state import AppState

from .conftest import make_household

TEXT = ("การประปานครหลวง น้ำประปาไม่ไหล ในวันพุธที่ 2 ธันวาคม 2569 เวลา 09.00 - 17.00 น. "
        "บริเวณ ถนนลาดพร้าว ตั้งแต่ซอยลาดพร้าว 101 ถึงซอยลาดพร้าว 130 ทั้งสองฝั่ง")
NOW = datetime(2026, 11, 29, 16, 0, tzinfo=BKK)
ROAD = [LineString([(100.6000, 13.7900), (100.6400, 13.7700)])]


class StubOSM:
    async def road_lines(self, road):
        return ROAD, ["ถนนลาดพร้าว"]

    async def soi_lines(self, road, soi):
        x = 100.6000 + (soi - 100) * 0.0012
        return [LineString([(x, 13.7900 - (x - 100.6) * 0.5), (x, 13.7700)])], [f"ซอยลาดพร้าว {soi}"]

    async def search_place(self, q, limit=5):
        return []

    async def district_polygon(self, d):
        return None


def _state(tmp_path, fake):
    st = AppState(settings=Settings(llm_provider="fake", database_path=tmp_path / "t.db"),
                  db=Database(tmp_path / "t.db"), osm=StubOSM(), google=None)
    st._router = LLMRouter(fake, None, 5)
    return st


def _script(fake: FakeProvider):
    fake.queue("ClassifyOut", {"is_announcement": True, "category": "water", "agency": "การประปานครหลวง", "in_bangkok_likely": True, "reason": "ประกาศน้ำไม่ไหล"})
    fake.queue("ExtractOut", {
        "title": "น้ำไม่ไหล ลาดพร้าว ซ.101–130", "effect": "no_water", "reason": None, "agency_advice": [],
        "windows": [{"date": "2026-12-02", "start_time": "09:00", "end_time": "17:00", "evidence": "วันพุธที่ 2 ธันวาคม 2569 เวลา 09.00 - 17.00 น."}],
        "areas": [{"kind": "soi_range", "road": "ลาดพร้าว", "soi_from": 101, "soi_to": 130, "side": "both",
                   "evidence": "ถนนลาดพร้าว ตั้งแต่ซอยลาดพร้าว 101 ถึงซอยลาดพร้าว 130"}],
    })
    fake.tool_script = [
        ("lookup_soi_junction", {"road": "ลาดพร้าว", "soi": 101}),
        ("lookup_soi_junction", {"road": "ลาดพร้าว", "soi": 130}),
        ("submit_segment", {"area_index": 0, "road": "ลาดพร้าว", "start": {"lat": 13.7894, "lng": 100.6012}, "end": {"lat": 13.7720, "lng": 100.6360}}),
    ]
    fake.queue("PlanOut", {"headline": "คืนนี้รองน้ำ 60 ลิตร", "summary": "น้ำไม่ไหลพุธ 9–17", "actions": [
        {"title": "ต้มน้ำชงนมเก็บไว้", "detail": "2 ลิตร", "anchor": "night_before", "offset_minutes": 0, "addresses": ["infant"], "priority": "critical"},
        {"title": "รองน้ำใส่ถัง", "detail": "60 ลิตร", "anchor": "night_before", "offset_minutes": 30, "addresses": ["household"], "priority": "important"}]})


async def test_same_notice_different_households(tmp_path):
    fake = FakeProvider()
    _script(fake)
    st = _state(tmp_path, fake)
    inside = make_household(id="in", soi_number=112, lat=13.7811, lng=100.6150)
    outside = make_household(id="out", road="สุขุมวิท", soi_number=11, lat=13.7419, lng=100.5542, district="วัฒนา")
    for h in (inside, outside):
        st.db.save_household(h)
    from datetime import datetime
    st.db.save_notice(NoticeRecord(id="n1", raw_text=TEXT, status="queued", created_at=datetime.now(BKK)))
    await run_notice(st, "n1", NOW)
    n = st.db.get_notice("n1")
    assert n.status == "done", n.message
    assert [t.key for t in n.trace] == ["clean", "classify", "extract", "guard", "ground", "match", "advise", "calendar"]
    levels = {i.household_id: i.level for i in n.impacts}
    assert levels == {"in": "high", "out": "none"}
    assert len(n.plans) == 1 and n.plans[0].household_id == "in"
    assert n.structured.geometries[0].length_m and n.structured.geometries[0].length_m > 1000


async def test_non_announcement_is_rejected_politely(tmp_path):
    fake = FakeProvider()
    fake.queue("ClassifyOut", {"is_announcement": False, "category": "other", "agency": None, "in_bangkok_likely": True, "reason": "เป็นข้อความแชท"})
    st = _state(tmp_path, fake)
    from datetime import datetime
    st.db.save_notice(NoticeRecord(id="n2", raw_text="พรุ่งนี้ไปกินหมูกระทะกันไหมเพื่อน ร้านแถวลาดพร้าว", status="queued", created_at=datetime.now(BKK)))
    await run_notice(st, "n2", NOW)
    n = st.db.get_notice("n2")
    assert n.status == "rejected" and "ไม่ใช่ประกาศ" in n.message


async def test_llm_failure_gives_honest_thai_message(tmp_path):
    fake = FakeProvider()  # nothing queued -> every call fails
    st = _state(tmp_path, fake)
    from datetime import datetime
    st.db.save_notice(NoticeRecord(id="n3", raw_text=TEXT, status="queued", created_at=datetime.now(BKK)))
    await run_notice(st, "n3", NOW)
    n = st.db.get_notice("n3")
    assert n.status == "failed" and n.message == "ระบบอ่านประกาศนี้ไม่สำเร็จ"
    assert n.raw_text == TEXT
