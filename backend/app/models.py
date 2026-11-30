"""Domain contracts shared by every pipeline stage.

LLM-facing models (`*Out`) are what the model must return; everything else is produced by code.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["water", "power", "road", "pm25", "other"]
Effect = Literal["no_water", "low_pressure", "power_off", "road_closed", "lane_closed", "traffic", "air_quality", "other"]

NeedTag = Literal[
    "infant", "toddler", "school_kid", "pregnant",
    "elderly", "bedridden", "wheelchair", "chronic_illness",
    "oxygen_concentrator", "cpap", "home_dialysis", "air_mattress", "insulin_fridge", "nebulizer",
    "asthma_allergy", "heart_lung",
    "pets", "aquarium",
    "wfh_internet", "online_seller", "food_shop_freezer", "night_shift_sleeper",
    "ev_charging", "water_pump_dependent", "high_floor_elevator",
]

NEED_LABELS_TH: dict[str, str] = {
    "infant": "ทารก (ต่ำกว่า 1 ขวบ)", "toddler": "เด็กเล็ก 1–5 ขวบ", "school_kid": "เด็กวัยเรียน", "pregnant": "หญิงตั้งครรภ์",
    "elderly": "ผู้สูงอายุ", "bedridden": "ผู้ป่วยติดเตียง", "wheelchair": "ผู้ใช้วีลแชร์", "chronic_illness": "โรคประจำตัว",
    "oxygen_concentrator": "เครื่องผลิตออกซิเจน", "cpap": "เครื่อง CPAP", "home_dialysis": "ฟอกไตที่บ้าน",
    "air_mattress": "ที่นอนลมกันแผลกดทับ", "insulin_fridge": "ยาที่ต้องแช่เย็น (อินซูลิน)", "nebulizer": "เครื่องพ่นยา",
    "asthma_allergy": "หอบหืด / ภูมิแพ้", "heart_lung": "โรคหัวใจ / ปอด",
    "pets": "สัตว์เลี้ยง", "aquarium": "ตู้ปลา (ปั๊มออกซิเจน)",
    "wfh_internet": "ทำงานที่บ้าน ต้องใช้เน็ต", "online_seller": "ขายของออนไลน์", "food_shop_freezer": "ร้านอาหาร / ตู้แช่",
    "night_shift_sleeper": "ทำงานกะดึก นอนกลางวัน",
    "ev_charging": "ชาร์จรถไฟฟ้าที่บ้าน", "water_pump_dependent": "ใช้ปั๊มน้ำ", "high_floor_elevator": "อยู่ชั้นสูง ต้องใช้ลิฟต์",
}

Housing = Literal["house", "townhouse", "shophouse", "condo_low", "condo_high", "dorm"]
WorkPattern = Literal["office", "wfh", "hybrid", "shift_night", "shop_at_home", "student", "retired"]
CommuteMode = Literal["walk", "bts", "mrt", "arl", "bus", "boat", "car", "motorcycle", "taxi", "bicycle"]


_HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class Members(BaseModel):
    adults: int = 1
    elderly: int = 0
    children: int = 0
    infants: int = 0


class HouseholdIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    lat: float
    lng: float
    district: str
    road: str | None = None
    soi_number: int | None = None
    soi_label: str | None = None
    housing: Housing = "house"
    floor: int | None = None
    has_water_tank: bool = False
    has_water_pump: bool = False
    members: Members = Members()
    needs: list[NeedTag] = []
    work_pattern: WorkPattern = "office"
    work_days: list[int] = []  # 0=Mon … 6=Sun: office days, hybrid office days, shop/school/shift days
    work_start: str | None = None  # HH:MM; shift start for night shift, opening time for a shop
    work_end: str | None = None
    sleep_start: str | None = None  # daytime sleep for night-shift workers
    sleep_end: str | None = None
    commute_modes: list[CommuteMode] = []
    commute_roads: list[str] = []
    leave_time: str = "07:30"
    return_time: str = "18:30"
    reminder_time: str = "20:00"
    # LINE family group: every send time comes from these, never from code constants
    morning_reminder_time: str = Field(default="07:00", pattern=_HHMM)  # short reminder on the morning of the event
    quiet_start: str = Field(default="22:00", pattern=_HHMM)  # no LINE messages from quiet_start until quiet_end
    quiet_end: str = Field(default="06:00", pattern=_HHMM)
    elder_call_name: str = Field(default="", max_length=30)  # how the family addresses the elder, e.g. แม่, คุณยาย
    backup_power: bool = False  # power bank / UPS / generator at home
    backup_oxygen: bool = False  # spare oxygen cylinder
    water_tank_litres: int | None = None
    building_generator: Literal["yes", "no", "unknown"] = "unknown"  # condo lifts and pumps on backup power
    elderly_alone_daytime: bool = False
    notes: str = ""
    ai_needs: list[NeedTag] = []
    ai_notes: list[str] = []


class Household(HouseholdIn):
    id: str
    ics_token: str
    google_connected: bool = False
    created_at: datetime

    @property
    def all_needs(self) -> list[str]:
        return sorted(set(self.needs) | set(self.ai_needs))


# ---------- LLM contracts ----------

class ClassifyOut(BaseModel):
    is_announcement: bool = Field(description="true only if this is a public notice from an agency about a planned/ongoing disruption")
    category: Category
    agency: str | None = Field(description="Issuing agency in Thai, e.g. การประปานครหลวง")
    in_bangkok_likely: bool
    reason: str = Field(description="One short Thai sentence explaining the decision")


class TimeWindowOut(BaseModel):
    date: str = Field(description="Gregorian date YYYY-MM-DD. Thai Buddhist year minus 543.")
    start_time: str | None = Field(description="HH:MM 24h, null if all day")
    end_time: str | None = Field(description="HH:MM 24h, null if unknown")
    evidence: str = Field(description="Exact substring of the notice that states this date/time")


class AreaOut(BaseModel):
    kind: Literal["soi_range", "road_segment", "whole_road", "place", "district", "subdistrict"]
    road: str | None = Field(description="Main road name without the word ถนน, e.g. ลาดพร้าว")
    soi_from: int | None = None
    soi_to: int | None = None
    side: Literal["both", "odd", "even", "unspecified"] = "unspecified"
    from_landmark: str | None = Field(default=None, description="Start landmark for road_segment, e.g. แยกลำสาลี")
    to_landmark: str | None = Field(default=None, description="End landmark for road_segment")
    place: str | None = Field(default=None, description="Named place for kind=place")
    district: str | None = Field(default=None, description="Bangkok district (เขต) if stated or obvious, without the word เขต")
    evidence: str = Field(description="Exact substring of the notice describing this area")


class ExtractOut(BaseModel):
    title: str = Field(description="Plain Thai headline <= 60 chars, e.g. น้ำไม่ไหล ลาดพร้าว ซ.101–130")
    effect: Effect
    reason: str | None = Field(description="Why (e.g. ซ่อมท่อ), null if not stated")
    windows: list[TimeWindowOut]
    areas: list[AreaOut]
    agency_advice: list[str] = Field(description="Advice the agency itself gave, verbatim-ish; empty if none")
    pm25_value: float | None = Field(default=None, description="PM2.5 µg/m³ if stated")


class AreaGeometry(BaseModel):
    area_index: int
    geojson: dict | None = None
    length_m: float | None = None
    confidence: float = 0.0
    method: str = ""
    notes: list[str] = []


class TimeWindow(BaseModel):
    start: datetime
    end: datetime
    all_day: bool = False


class NoticeStructured(BaseModel):
    """Validated output of classify + extract + guards. This is the JSON 'ประกาศ' contract."""
    agency: str | None
    category: Category
    effect: Effect
    title: str
    reason: str | None
    windows: list[TimeWindow]
    areas: list[AreaOut]
    geometries: list[AreaGeometry] = []
    agency_advice: list[str] = []
    pm25_value: float | None = None
    source_url: str | None = None


ImpactLevel = Literal["none", "low", "medium", "high"]


class Impact(BaseModel):
    household_id: str
    level: ImpactLevel
    confidence: float
    distance_m: float | None = None
    matched_area: int | None = None
    reasons: list[str]
    urgent: bool = False


Anchor = Literal["night_before", "before_start", "at_start", "during", "at_end", "after_end"]


class ActionOut(BaseModel):
    title: str = Field(description="Imperative Thai, <= 50 chars, starts with a verb")
    detail: str = Field(description="<= 140 chars, concrete quantities when possible")
    anchor: Anchor
    offset_minutes: int = Field(description="Minutes relative to anchor; negative = before. night_before is relative to the household reminder time")
    addresses: list[str] = Field(description="Need tags from the household this action serves, or 'household' for everyone")
    priority: Literal["critical", "important", "nice"]


class PlanOut(BaseModel):
    headline: str = Field(description="<= 70 chars, action first, e.g. คืนนี้รองน้ำ 60 ลิตร พรุ่งนี้น้ำไม่ไหล 9–17 น.")
    summary: str = Field(description="<= 3 short lines in plain Thai")
    actions: list[ActionOut]


class PlannedAction(ActionOut):
    at: datetime


class HouseholdPlan(BaseModel):
    household_id: str
    headline: str
    summary: str
    actions: list[PlannedAction]
    coverage_repaired: bool = False
    dropped: list[str] = []


class TraceStep(BaseModel):
    key: str
    title: str
    status: Literal["running", "ok", "warn", "failed", "skipped"] = "running"
    started_at: datetime
    ms: int | None = None
    actor: Literal["code", "ai", "tool"] = "code"
    provider: str | None = None
    detail: str | None = None
    data: dict | list | None = None


NoticeStatus = Literal["queued", "running", "done", "rejected", "failed"]


class NoticeRecord(BaseModel):
    id: str
    raw_text: str
    clean_text: str | None = None
    source_url: str | None = None
    status: NoticeStatus
    message: str | None = None
    created_at: datetime
    content_hash: str | None = None
    origin: str | None = None  # live feed that brought this notice in (air4thai, mwa, mea, longdo); None = admin
    structured: NoticeStructured | None = None
    impacts: list[Impact] = []
    plans: list[HouseholdPlan] = []
    trace: list[TraceStep] = []


class CalendarEvent(BaseModel):
    key: str
    household_id: str
    notice_id: str
    title: str
    description: str
    start: datetime | date
    end: datetime | date
    all_day: bool
    reminder_minutes: int | None
    transparent: bool = True
    actions: list[dict] = []  # for the app's own day view; not sent to Google or .ics
