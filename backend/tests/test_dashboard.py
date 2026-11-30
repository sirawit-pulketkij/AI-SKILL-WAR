from datetime import datetime, timedelta

from app.dashboard import build_dashboard
from app.models import HouseholdPlan, Impact, NoticeRecord, NoticeStructured, TimeWindow, TraceStep
from app.pipeline.understand import BKK

from .conftest import make_household

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=BKK)


def notice(nid: str, start: datetime, impacts: list[Impact], provider: str = "gemini:primary", repaired: bool = False) -> NoticeRecord:
    s = NoticeStructured(agency=None, reason=None, category="water", effect="no_water", title=f"น้ำไม่ไหล {nid}",
                         windows=[TimeWindow(start=start, end=start + timedelta(hours=8))], areas=[])
    trace = [
        TraceStep(key="classify", title="c", status="ok", started_at=NOW, ms=900, actor="ai", provider=provider),
        TraceStep(key="guard", title="g", status="warn", started_at=NOW, ms=2, data={"corrections": ["ปี พ.ศ."]}),
        TraceStep(key="advise", title="a", status="ok", started_at=NOW, ms=3000, actor="ai", provider="gemini:primary"),
    ]
    plans = [HouseholdPlan(household_id=i.household_id, headline="h", summary="s", actions=[], coverage_repaired=repaired)
             for i in impacts if i.level != "none"]
    return NoticeRecord(id=nid, raw_text="x", status="done", created_at=NOW, structured=s, impacts=impacts, plans=plans, trace=trace)


def imp(hid: str, level: str, urgent: bool = False) -> Impact:
    return Impact(household_id=hid, level=level, confidence=0.9, reasons=["r"], urgent=urgent)


def test_counts_unique_households_at_their_worst_level():
    a = make_household(id="a", name="บ้านจริงเอ", needs=["infant"])
    b = make_household(id="b", name="บ้านจริงบี", needs=["oxygen_concentrator"], district="บางนา")
    c = make_household(id="c", name="บ้านจริงซี", needs=[])
    n1 = notice("n1", NOW + timedelta(days=1), [imp("a", "low"), imp("b", "high", urgent=True), imp("c", "none")])
    n2 = notice("n2", NOW + timedelta(days=2), [imp("a", "medium")], provider="gemini:fallback", repaired=True)
    old = notice("old", NOW - timedelta(days=3), [imp("c", "high")])
    d = build_dashboard([a, b, c], [n1, n2, old], NOW, "gemini:primary")

    assert d["notices"]["current"] == 2 and d["notices"]["past"] == 1
    assert d["reach"]["affected"] == 2
    assert d["reach"]["urgent"] == 1
    assert d["reach"]["by_level"] == {"high": 1, "medium": 1, "low": 0}
    assert {v["need"] for v in d["reach"]["vulnerable"]} == {"infant", "oxygen_concentrator"}
    assert [len(day["notices"]) for day in d["upcoming"][:3]] == [0, 1, 1]
    assert d["upcoming"][1]["notices"][0]["urgent"] == 1 and d["upcoming"][1]["notices"][0]["start"].startswith("2026-12-01")
    assert [a["kind"] for a in d["attention"]] == ["urgent"]
    assert d["ai"]["fallback_calls"] == 1 and d["ai"]["ai_calls"] == 6
    assert d["ai"]["guard_corrections"] == 3
    assert d["ai"]["coverage_repaired"] == 1
    assert "บ้านจริง" not in str(d)


def test_empty_system():
    d = build_dashboard([], [], NOW, "")
    assert d["reach"]["affected"] == 0 and d["ai"]["avg_total_ms"] is None and len(d["upcoming"]) == 7
    assert d["attention"] == []
