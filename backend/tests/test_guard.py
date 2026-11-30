from datetime import datetime

from app.models import AreaOut, ClassifyOut, ExtractOut, TimeWindowOut
from app.pipeline.understand import BKK, guard_extraction

TEXT = "น้ำไม่ไหล วันพุธที่ 2 ธันวาคม 2569 เวลา 09.00 - 17.00 น. บริเวณ ถนนลาดพร้าว ตั้งแต่ซอยลาดพร้าว 101 ถึงซอยลาดพร้าว 130 ทั้งสองฝั่ง"
CLS = ClassifyOut(is_announcement=True, category="water", agency="การประปานครหลวง", in_bangkok_likely=True, reason="")


def _ext(**kw):
    base = dict(
        title="น้ำไม่ไหล", effect="no_water", reason=None, agency_advice=[],
        windows=[TimeWindowOut(date="2026-12-02", start_time="09:00", end_time="17:00", evidence="วันพุธที่ 2 ธันวาคม 2569 เวลา 09.00 - 17.00 น.")],
        areas=[AreaOut(kind="soi_range", road="ถนนลาดพร้าว", soi_from=101, soi_to=130, side="both",
                       evidence="ถนนลาดพร้าว ตั้งแต่ซอยลาดพร้าว 101 ถึงซอยลาดพร้าว 130")],
    )
    base.update(kw)
    return ExtractOut(**base)


def test_clean_extraction_passes_and_normalises_road():
    s, notes = guard_extraction(_ext(), CLS, TEXT, datetime(2026, 11, 29, tzinfo=BKK))
    assert notes == []
    assert s.windows[0].start == datetime(2026, 12, 2, 9, 0, tzinfo=BKK)
    assert s.areas[0].road == "ลาดพร้าว"


def test_wrong_year_from_model_is_corrected_by_code():
    bad = _ext(windows=[TimeWindowOut(date="2569-12-02", start_time="09:00", end_time="17:00",
                                      evidence="วันพุธที่ 2 ธันวาคม 2569 เวลา 09.00 - 17.00 น.")])
    s, notes = guard_extraction(bad, CLS, TEXT, datetime(2026, 11, 29, tzinfo=BKK))
    assert s.windows[0].start.year == 2026
    assert any("แก้วันที่" in n for n in notes)


def test_hallucinated_area_is_dropped():
    bad = _ext(areas=[AreaOut(kind="whole_road", road="พหลโยธิน", evidence="ถนนพหลโยธินตลอดสาย")])
    s, notes = guard_extraction(bad, CLS, TEXT, datetime(2026, 11, 29, tzinfo=BKK))
    assert s.areas == []
    assert any("ตัดพื้นที่" in n for n in notes)
