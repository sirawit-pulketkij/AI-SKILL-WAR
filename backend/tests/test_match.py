from datetime import datetime

from shapely.geometry import LineString

from app.config import Settings
from app.models import AreaGeometry, AreaOut, NoticeStructured, TimeWindow
from app.pipeline import geometry as geo
from app.pipeline.match import match_household
from app.pipeline.understand import BKK

from .conftest import make_household

S = Settings(llm_provider="fake")
W = [TimeWindow(start=datetime(2026, 12, 2, 9, tzinfo=BKK), end=datetime(2026, 12, 2, 17, tzinfo=BKK))]


def notice(area: AreaOut, geom=None, effect="no_water", category="water") -> NoticeStructured:
    geoms = [AreaGeometry(area_index=0, geojson=geo.to_geojson(geom), confidence=0.9)] if geom is not None else []
    return NoticeStructured(agency="กปน.", category=category, effect=effect, title="t", reason=None, windows=W, areas=[area], geometries=geoms)


SOI = AreaOut(kind="soi_range", road="ลาดพร้าว", soi_from=101, soi_to=130, side="both", evidence="x")


def test_soi_inside_range_is_high_without_geometry():
    imp = match_household(notice(SOI), make_household(), S)
    assert imp.level == "high" and imp.urgent  # infant + no_water
    assert "112" in imp.reasons[0]


def test_odd_side_excludes_even_soi():
    odd = SOI.model_copy(update={"side": "odd"})
    imp = match_household(notice(odd), make_household(), S)
    assert imp.level == "none"


def test_same_road_outside_range_is_silent():
    imp = match_household(notice(SOI), make_household(soi_number=71, lat=13.80020, lng=100.60060), S)
    assert imp.level == "none"


def test_distance_match_for_household_without_soi():
    line = LineString([(100.6170, 13.7811), (100.6200, 13.7811)])
    imp = match_household(notice(SOI, line), make_household(road=None, soi_number=None), S)
    assert imp.level == "high" and imp.distance_m is not None and imp.distance_m < 150


def test_far_household_is_none():
    line = LineString([(100.50, 13.70), (100.51, 13.70)])
    imp = match_household(notice(SOI, line), make_household(road="สุขุมวิท", soi_number=11, district="วัฒนา"), S)
    assert imp.level == "none"


def test_road_closure_on_commute_route_during_rush_hour():
    area = AreaOut(kind="road_segment", road="พระราม 9", from_landmark="แยกพระราม 9", to_landmark="แยกอโศก", evidence="x")
    n = notice(area, effect="lane_closed", category="road")
    n.windows = [TimeWindow(start=datetime(2026, 12, 2, 6, tzinfo=BKK), end=datetime(2026, 12, 2, 10, tzinfo=BKK))]
    imp = match_household(n, make_household(road="สุขุมวิท", soi_number=11, commute_roads=["พระราม 9"], leave_time="07:30"), S)
    assert imp.level == "high"
