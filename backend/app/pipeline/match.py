"""Who is affected, decided by code only (Requirement 4). The model never sets an impact level."""
from datetime import datetime, timedelta

from shapely.geometry import Point

from app.config import Settings
from app.models import NEED_LABELS_TH, AreaGeometry, AreaOut, Household, Impact, NoticeStructured
from app.pipeline import geometry as geo
from app.pipeline.osm import normalize_road
from app.pipeline.schedule import _hm, work_days

CRITICAL_NEEDS: dict[str, set[str]] = {
    "power_off": {"oxygen_concentrator", "cpap", "home_dialysis", "air_mattress", "insulin_fridge", "nebulizer",
                  "bedridden", "high_floor_elevator"},
    "no_water": {"infant", "home_dialysis", "bedridden", "water_pump_dependent"},
    "low_pressure": {"home_dialysis", "water_pump_dependent", "high_floor_elevator"},
    "air_quality": {"asthma_allergy", "heart_lung", "infant", "pregnant"},
    "road_closed": {"wheelchair"},
}
LEVELS = ["none", "low", "medium", "high"]

DEFAULT_REASON = "บ้านอยู่นอกพื้นที่ที่ประกาศ"


def _rank(level: str) -> int:
    return LEVELS.index(level)


def _road_key(name: str | None) -> str:
    return normalize_road(name).replace(" ", "") if name else ""


def _same_road(a: str | None, b: str | None) -> bool:
    ka, kb = _road_key(a), _road_key(b)
    return bool(ka) and ka == kb


def _district_key(name: str | None) -> str:
    if not name:
        return ""
    return name.replace("เขต", "").replace(" ", "").strip()


def _same_district(a: str | None, b: str | None) -> bool:
    ka, kb = _district_key(a), _district_key(b)
    return bool(ka) and ka == kb


def _soi_in_range(soi: int, area: AreaOut) -> tuple[bool, bool]:
    """(inside the numeric range, on the right side)."""
    lo, hi = min(area.soi_from, area.soi_to), max(area.soi_from, area.soi_to)
    inside = lo <= soi <= hi
    if area.side == "odd":
        side_ok = soi % 2 == 1
    elif area.side == "even":
        side_ok = soi % 2 == 0
    else:
        side_ok = True
    return inside, side_ok


def _geometry(notice: NoticeStructured, i: int) -> AreaGeometry | None:
    for g in notice.geometries:
        if g.area_index == i:
            return g
    return None


def _commute_overlap(notice: NoticeStructured, h: Household) -> bool:
    """A window overlaps leave−30…leave+90 or return−90…return+30 on a commute day (all-day windows count)."""
    days = set(work_days(h))
    if not days:
        return False
    leave, back = _hm(h.leave_time, "07:30"), _hm(h.return_time, "18:30")
    for w in notice.windows:
        d = w.start.date() - timedelta(days=1)
        while d <= w.end.date():
            if d.weekday() in days:
                if w.all_day and w.start.date() <= d <= w.end.date():
                    return True
                tz = w.start.tzinfo
                lt = datetime.combine(d, leave, tzinfo=tz)
                rt = datetime.combine(d, back, tzinfo=tz)
                for s, e in ((lt - timedelta(minutes=30), lt + timedelta(minutes=90)),
                             (rt - timedelta(minutes=90), rt + timedelta(minutes=30))):
                    if s < w.end and e > w.start:
                        return True
            d += timedelta(days=1)
    return False


def _range_text(area: AreaOut) -> str:
    return f"{min(area.soi_from, area.soi_to)}–{max(area.soi_from, area.soi_to)}"


def _match_area(i: int, area: AreaOut, notice: NoticeStructured, h: Household, s: Settings) -> dict:
    g = _geometry(notice, i)
    base = g.confidence if g else 0.0
    level, conf, reasons = "none", base, []
    hit = miss = False

    # (1) symbolic check on the household's own road
    if _same_road(area.road, h.road):
        road = normalize_road(area.road)
        if area.kind == "soi_range" and area.soi_from is not None and area.soi_to is not None and h.soi_number is not None:
            inside, side_ok = _soi_in_range(h.soi_number, area)
            if inside and side_ok:
                hit = True
                side = {"odd": " ฝั่งเลขคี่", "even": " ฝั่งเลขคู่"}.get(area.side, "")
                reasons.append(f"บ้านอยู่ ซ.{road} {h.soi_number} ซึ่งอยู่ในช่วงซอย {_range_text(area)}{side}")
            else:
                miss = True
                reasons.append(f"ซ.{h.soi_number} อยู่นอกช่วงซอย {_range_text(area)}" + ("" if side_ok else " (ผิดฝั่ง)"))
        elif area.kind == "whole_road":
            hit = True
            reasons.append(f"บ้านอยู่บนถนน{road} ซึ่งประกาศตลอดสาย")
    if hit:
        level, conf = "high", max(base, 0.9)

    # (2) commute route, road notices only
    if notice.category == "road" and area.road and any(_same_road(area.road, r) for r in h.commute_roads):
        rush = _commute_overlap(notice, h)
        c_level = "high" if rush else "medium"
        road = normalize_road(area.road)
        reasons.append(f"ถนน{road} อยู่บนเส้นทางเดินทางประจำของบ้าน"
                       + (" และช่วงเวลาตรงกับเวลาออกจากบ้านหรือกลับบ้าน" if rush else " แต่ช่วงเวลาไม่ตรงกับเวลาเดินทาง"))
        if _rank(c_level) > _rank(level):
            level = c_level
        conf = max(conf, 0.85)

    # (3) distance to the grounded geometry
    dist = None
    if g is not None and g.geojson:
        dist = geo.distance_m(geo.from_geojson(g.geojson), Point(h.lng, h.lat))
    if not hit and dist is not None and dist <= s.match_near_m:
        d_level = "medium" if miss else "high"
        if _rank(d_level) > _rank(level):
            level = d_level
        reasons.append(f"บ้านห่างจากพื้นที่ในประกาศประมาณ {dist:.0f} ม.")
    elif not hit and dist is not None and dist <= s.match_maybe_m and level == "none":
        level, conf = ("low" if miss else "medium"), conf * 0.8
        reasons.append(f"บ้านห่างจากพื้นที่ในประกาศประมาณ {dist:.0f} ม. อาจได้รับผลกระทบ")
    elif level == "none" and not miss and _same_district(area.district, h.district):
        level, conf = "low", 0.4
        reasons.append(f"บ้านอยู่ในเขต{_district_key(h.district)} เดียวกับพื้นที่ในประกาศ")

    return {"index": i, "level": level, "confidence": round(min(conf, 1.0), 3), "distance": dist,
            "reasons": reasons, "miss": miss}


def _critical(effect: str, h: Household) -> list[str]:
    return sorted(CRITICAL_NEEDS.get(effect, set()) & set(h.all_needs))


def _critical_reason(tags: list[str]) -> str:
    return "ในบ้านมีผู้ที่ได้รับผลกระทบรุนแรง: " + ", ".join(NEED_LABELS_TH.get(t, t) for t in tags)


def _match_pm25(notice: NoticeStructured, h: Household) -> Impact:
    covered = (not notice.areas
               or any(_same_district(a.district, h.district) for a in notice.areas)
               or any(a.kind == "whole_road" for a in notice.areas))
    if not covered:
        return Impact(household_id=h.id, level="none", confidence=0.8, reasons=["ประกาศฝุ่นไม่ครอบคลุมเขตของบ้าน"])
    value = notice.pm25_value or 0
    rank = 3 if value > 75 else 2 if value > 37.5 else 1
    critical = _critical("air_quality", h)
    if critical:
        rank = min(rank + 1, 3)
    level = LEVELS[rank]
    reasons = [f"ค่าฝุ่น PM2.5 {value:g} µg/m³ ในพื้นที่ของบ้าน"]
    if critical:
        reasons.append(_critical_reason(critical))
    return Impact(household_id=h.id, level=level, confidence=0.8, reasons=reasons,
                  urgent=level == "high" and bool(critical))


def match_household(notice: NoticeStructured, h: Household, s: Settings) -> Impact:
    if notice.category == "pm25":
        return _match_pm25(notice, h)

    best = None
    for i, area in enumerate(notice.areas):
        r = _match_area(i, area, notice, h, s)
        if best is None or (_rank(r["level"]), r["confidence"]) > (_rank(best["level"]), best["confidence"]):
            best = r

    if best is None or best["level"] == "none":
        reasons = [DEFAULT_REASON]
        misses = [x for x in (best["reasons"] if best else []) if "นอกช่วงซอย" in x]
        reasons += misses
        return Impact(household_id=h.id, level="none", confidence=0.5,
                      distance_m=round(best["distance"], 1) if best and best["distance"] is not None else None,
                      reasons=reasons)

    level = best["level"]
    reasons = list(best["reasons"])
    critical = _critical(notice.effect, h)
    urgent = False
    if critical and level in ("high", "medium"):
        reasons.append(_critical_reason(critical))
        urgent = level == "high"
    return Impact(household_id=h.id, level=level, confidence=best["confidence"],
                  distance_m=round(best["distance"], 1) if best["distance"] is not None else None,
                  matched_area=best["index"], reasons=reasons, urgent=urgent)
