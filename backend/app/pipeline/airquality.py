"""Live PM2.5 from Air4Thai (Pollution Control Department) → one PM2.5 notice per day (Requirement 6.5).

Code picks each household's nearest station, decides the level from the measured value and the household's
risk group; the model only writes the plan for households above the alert line.
"""
import logging
import math
import ssl
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

import certifi
import httpx

from ..config import Settings
from ..models import Household, Impact, NoticeRecord, NoticeStructured, TimeWindow
from ..models import NEED_LABELS_TH
from ..state import AppState
from .match import CRITICAL_NEEDS, LEVELS
from .understand import BKK

log = logging.getLogger(__name__)

AGENCY = "กรมควบคุมมลพิษ (Air4Thai)"
FETCH_FAIL = "ดึงค่าฝุ่นจาก Air4Thai ไม่สำเร็จ ลองใหม่อีกครั้ง"
NO_READINGS = "ยังไม่มีค่าฝุ่นสดจากสถานีในกรุงเทพฯ ลองใหม่อีกครั้ง"
ALL_CLEAR = "ค่าฝุ่นอยู่ในเกณฑ์ ไม่มีบ้านใดต้องเตรียมตัว"
HIGH_UGM3 = 75.0


@dataclass(frozen=True)
class Reading:
    station_id: str
    name: str
    area: str
    lat: float
    lng: float
    pm25: float
    at: datetime


def _reading_time(last: dict) -> datetime:
    d = datetime.strptime(f"{last['date']} {last['time']}", "%Y-%m-%d %H:%M")
    return d.replace(tzinfo=BKK)


def parse_readings(payload: dict, now: datetime, max_age_h: float) -> list[Reading]:
    """Bangkok stations with a fresh, valid PM2.5 value. Air4Thai uses -1 for 'no data'."""
    out: list[Reading] = []
    oldest = now - timedelta(hours=max_age_h)
    for st in (payload or {}).get("stations", []) or []:
        try:
            area = str(st.get("areaTH") or "")
            if "กรุงเทพ" not in area:
                continue
            last = st["AQILast"]
            value = float(last["PM25"]["value"])
            if value < 0 or math.isnan(value):
                continue
            at = _reading_time(last)
            if at < oldest or at > now + timedelta(hours=1):
                continue
            out.append(Reading(
                station_id=str(st["stationID"]), name=str(st.get("nameTH") or st["stationID"]).strip(), area=area.strip(),
                lat=float(st["lat"]), lng=float(st["long"]), pm25=value, at=at,
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def readings_to_data(r: Reading) -> dict:
    d = asdict(r)
    d["at"] = r.at.isoformat()
    return d


def readings_from_trace(n: NoticeRecord) -> list[Reading]:
    """Station readings saved by the fetch step; empty for notices that were not a live Air4Thai pull."""
    step = next((t for t in n.trace if t.key == "fetch"), None)
    if step is None or not isinstance(step.data, list):
        return []
    out: list[Reading] = []
    for d in step.data:
        try:
            at = d["at"] if isinstance(d["at"], datetime) else datetime.fromisoformat(d["at"])
            out.append(Reading(str(d["station_id"]), str(d["name"]), str(d.get("area", "")), float(d["lat"]),
                               float(d["lng"]), float(d["pm25"]), at))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def tls_context(settings: Settings) -> ssl.SSLContext:
    """Normal certificate verification plus the Let's Encrypt intermediate that air4thai.pcd.go.th fails to send."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    extra = settings.air4thai_extra_ca
    if extra and extra.exists():
        ctx.load_verify_locations(cafile=str(extra))
    return ctx


async def fetch_readings(settings: Settings, now: datetime) -> list[Reading]:
    async with httpx.AsyncClient(timeout=20, verify=tls_context(settings), follow_redirects=True,
                                 headers={"user-agent": settings.osm_user_agent}) as c:
        r = await c.get(settings.air4thai_url)
        r.raise_for_status()
        return parse_readings(r.json(), now, settings.aq_max_age_h)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def nearest_station(h: Household, readings: list[Reading]) -> tuple[Reading, float] | None:
    best: tuple[Reading, float] | None = None
    for r in readings:
        km = haversine_km(h.lat, h.lng, r.lat, r.lng)
        if best is None or km < best[1]:
            best = (r, km)
    return best


def match_air_quality(h: Household, readings: list[Reading], s: Settings) -> tuple[Impact, Reading | None]:
    near = nearest_station(h, readings)
    if near is None or near[1] > s.aq_max_station_km:
        return Impact(household_id=h.id, level="none", confidence=0.8,
                      reasons=[f"ไม่มีสถานีวัดฝุ่นในระยะ {s.aq_max_station_km:g} กม. จากบ้าน"]), None
    r, km = near
    confidence = 0.9 if km <= 3 else 0.7 if km <= 6 else 0.5
    reasons = [f"สถานี{r.name} ห่างบ้าน {km:.1f} กม. วัดได้ {r.pm25:g} µg/m³ ({r.at.astimezone(BKK):%H:%M} น.)"]
    if r.pm25 <= s.aq_alert_ugm3:
        reasons.append(f"ค่าฝุ่นไม่เกิน {s.aq_alert_ugm3:g} µg/m³ ยังอยู่ในเกณฑ์")
        return Impact(household_id=h.id, level="none", confidence=confidence, distance_m=round(km * 1000),
                      reasons=reasons), r
    level = "high" if r.pm25 > HIGH_UGM3 else "medium"
    critical = sorted(CRITICAL_NEEDS["air_quality"] & set(h.all_needs))
    if critical:
        level = LEVELS[min(LEVELS.index(level) + 1, len(LEVELS) - 1)]
        reasons.append("ในบ้านมีผู้ที่ได้รับผลกระทบรุนแรง: " + ", ".join(NEED_LABELS_TH.get(t, t) for t in critical))
    return Impact(household_id=h.id, level=level, confidence=confidence, distance_m=round(km * 1000),
                  reasons=reasons, urgent=level == "high" and bool(critical)), r


def _raw_text(readings: list[Reading]) -> str:
    lines = [f"{AGENCY} ค่าฝุ่น PM2.5 รายสถานีในกรุงเทพมหานคร"]
    for r in sorted(readings, key=lambda x: -x.pm25):
        lines.append(f"สถานี{r.name} ({r.area}) PM2.5 {r.pm25:g} µg/m³ เวลา {r.at.astimezone(BKK):%H:%M} น.")
    return "\n".join(lines)


async def run_air_quality(st: AppState, notice_id: str) -> None:
    from .orchestrator import Run, Stop, _finish, _reset, deliver_calendar, plan_for_affected

    n = st.db.get_notice(notice_id)
    if n is None:
        return
    _reset(n)
    r = Run(st, n)
    r.save()
    now = datetime.now(BKK)

    async def body() -> None:
        async with r.step("fetch", "ดึงค่าฝุ่นสดจาก Air4Thai", actor="tool") as t:
            try:
                readings = await fetch_readings(st.settings, now)
            except Exception as e:
                log.warning("air4thai fetch failed: %s", type(e).__name__)
                t.status = "failed"
                t.detail = FETCH_FAIL
                raise Stop("failed", FETCH_FAIL)
            t.data = [readings_to_data(x) for x in readings]
            t.detail = f"ได้ค่าสดจาก {len(readings)} สถานีในกรุงเทพฯ"
            if not readings:
                raise Stop("failed", NO_READINGS)

        top = max(x.pm25 for x in readings)
        n.raw_text = n.clean_text = _raw_text(readings)
        s = NoticeStructured(
            agency=AGENCY, category="pm25", effect="air_quality",
            title=f"ฝุ่น PM2.5 กรุงเทพฯ วันนี้ สูงสุด {top:g} µg/m³", reason=None,
            windows=[TimeWindow(start=now, end=now + timedelta(hours=24))], areas=[], pm25_value=top,
            source_url=st.settings.air4thai_url,
        )
        n.structured = s

        households = {h.id: h for h in st.db.list_households()}
        stations: dict[str, Reading] = {}
        async with r.step("match", "จับคู่บ้านกับสถานีวัดที่ใกล้ที่สุด") as t:
            impacts = []
            for h in households.values():
                impact, station = match_air_quality(h, readings, st.settings)
                impacts.append(impact)
                if station is not None:
                    stations[h.id] = station
            n.impacts = impacts
            t.data = [i.model_dump(mode="json") for i in impacts]
            hit = sum(1 for i in impacts if i.level != "none")
            t.detail = f"ฝุ่นเกินเกณฑ์ใกล้ {hit} จาก {len(impacts)} บ้าน" if hit else ALL_CLEAR

        def notice_for(h: Household) -> NoticeStructured:
            station = stations.get(h.id)
            return s.model_copy(update={"pm25_value": station.pm25}) if station else s

        await plan_for_affected(st, r, notice_for, impacts, households, now)
        if not n.plans:
            n.message = ALL_CLEAR

        async with r.step("calendar", "วางลงปฏิทิน") as t:
            await deliver_calendar(st, n, r, t)

    await _finish(r, body())


def new_air_quality_notice(now: datetime) -> NoticeRecord:
    """One notice per day: refreshing replaces today's record instead of piling up duplicates."""
    local = now.astimezone(BKK) if now.tzinfo else now.replace(tzinfo=BKK)
    return NoticeRecord(id=f"aq-{local:%Y%m%d}", raw_text=f"อ่านค่าฝุ่น PM2.5 สดจาก {AGENCY}", status="queued",
                        created_at=now)
