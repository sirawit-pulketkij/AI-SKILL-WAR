"""Routine-aware matching and plan hints."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.config import Settings
from app.models import AreaOut, NoticeStructured, TimeWindow
from app.pipeline.advise import computed_hints
from app.pipeline.match import match_household
from app.pipeline.osm import split_soi
from app.pipeline.schedule import presence
from app.pipeline.understand import BKK

from .conftest import make_household

WED_9_17 = (datetime(2026, 12, 2, 9, tzinfo=BKK), datetime(2026, 12, 2, 17, tzinfo=BKK))  # a Wednesday


def test_presence_follows_office_days():
    office_mon_tue = make_household(work_pattern="hybrid", work_days=[0, 1], leave_time="08:00", return_time="18:00")
    office_wed = make_household(work_pattern="hybrid", work_days=[2], leave_time="08:00", return_time="18:00")
    assert presence(office_mon_tue, *WED_9_17) == "home"
    assert presence(office_wed, *WED_9_17) == "away"
    assert presence(make_household(work_pattern="wfh"), *WED_9_17) == "home"


def test_night_shift_daytime_sleep_is_flagged():
    h = make_household(work_pattern="shift_night", work_start="22:00", work_end="06:00", sleep_start="08:00", sleep_end="15:00")
    n = NoticeStructured(agency="กฟน.", category="power", effect="power_off", title="t", reason=None,
                         windows=[TimeWindow(start=WED_9_17[0], end=WED_9_17[1])], areas=[])
    hints = computed_hints(n, h)
    assert hints["window_overlaps_daytime_sleep"] is True and hints["working_member_during_window"] == "home"


def test_tank_covers_need_hint():
    n = NoticeStructured(agency="กปน.", category="water", effect="no_water", title="t", reason=None,
                         windows=[TimeWindow(start=WED_9_17[0], end=WED_9_17[1])], areas=[])
    assert computed_hints(n, make_household(has_water_tank=True, water_tank_litres=1000))["tank_covers_need"] is True


def test_road_closure_on_a_non_office_day_is_not_rush_hour_hit():
    area = AreaOut(kind="road_segment", road="พระราม 9", evidence="x")
    n = NoticeStructured(agency="จราจร", category="road", effect="lane_closed", title="t", reason=None,
                         windows=[TimeWindow(start=datetime(2026, 12, 2, 6, tzinfo=BKK), end=datetime(2026, 12, 2, 10, tzinfo=BKK))], areas=[area])
    common = dict(road="สุขุมวิท", soi_number=11, commute_roads=["พระราม 9"], leave_time="07:30", work_pattern="hybrid")
    assert match_household(n, make_household(work_days=[2], **common), Settings(llm_provider="fake")).level == "high"
    assert match_household(n, make_household(work_days=[0, 4], **common), Settings(llm_provider="fake")).level == "medium"


def test_split_soi_names():
    assert split_soi("ซอยลาดพร้าว 112") == ("ลาดพร้าว", 112)
    assert split_soi("ซอยบางนา - ตราด 25") == ("บางนา-ตราด", 25)
    assert split_soi("ถนนสุขุมวิท") == ("สุขุมวิท", None)


def test_household_outside_bangkok_is_rejected():
    from app import main

    main._signup_limit._hits.clear()
    r = TestClient(main.app).post("/api/households", json={"name": "เชียงใหม่", "lat": 18.79, "lng": 98.98, "district": "x"})
    assert r.status_code == 422 and "นอกกรุงเทพ" in r.json()["detail"]


def test_reverse_fills_road_soi_and_district(monkeypatch):
    from app import main

    async def addr(lat, lng):
        return {"suburb": "เขตวังทองหลาง", "road": "ถนนลาดพร้าว"}

    monkeypatch.setattr(main.state.osm, "reverse", addr)
    monkeypatch.setattr(main.state.osm, "nearest_named_way", lambda lat, lng, max_m=120: ("ซอยลาดพร้าว 112", 3.0))
    main._map_limit._hits.clear()
    c = TestClient(main.app)
    assert c.get("/api/places/reverse", params={"lat": 13.779, "lng": 100.6185}).json() == {
        "road": "ลาดพร้าว", "soi_number": 112, "district": "วังทองหลาง"}
    assert c.get("/api/places/reverse", params={"lat": 18.79, "lng": 98.98}).status_code == 422
