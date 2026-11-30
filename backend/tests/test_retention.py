"""Notice age: expired notices are refused before any map or plan work, ended windows are trimmed,
duplicates reuse the earlier result, and past calendar events are left alone."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.calendar.plan import all_events_for_household
from app.llm.fake import FakeProvider
from app.models import HouseholdPlan, Impact, NoticeRecord, NoticeStructured, PlannedAction, TimeWindow
from app.pipeline.orchestrator import run_notice
from app.pipeline.retention import content_hash, implausible_dates, is_expired
from app.pipeline.understand import BKK

from .conftest import make_household
from .test_pipeline import TEXT, _script, _state

LATER = datetime(2026, 12, 3, 9, 0, tzinfo=BKK)  # the notice ran 2 Dec 09:00–17:00


async def test_expired_notice_is_rejected_before_ground_and_advise(tmp_path):
    fake = FakeProvider()
    _script(fake)
    st = _state(tmp_path, fake)
    st.db.save_household(make_household(id="in"))
    st.db.save_notice(NoticeRecord(id="old", raw_text=TEXT, status="queued", created_at=LATER))
    await run_notice(st, "old", LATER)
    n = st.db.get_notice("old")
    assert n.status == "rejected" and "สิ้นสุดไปแล้ว" in n.message
    assert "run_tools" not in fake.calls and "PlanOut" not in fake.calls
    assert [t.key for t in n.trace] == ["clean", "classify", "extract", "guard"]


async def test_ended_windows_are_trimmed(tmp_path):
    fake = FakeProvider()
    _script(fake)
    two_days = fake.json_responses["ExtractOut"][0]
    two_days["windows"].append({"date": "2026-12-04", "start_time": "09:00", "end_time": "17:00",
                                "evidence": "วันศุกร์ที่ 4 ธันวาคม 2569 เวลา 09.00 - 17.00 น."})
    st = _state(tmp_path, fake)
    st.db.save_household(make_household(id="in"))
    text = TEXT + " และวันศุกร์ที่ 4 ธันวาคม 2569 เวลา 09.00 - 17.00 น."
    st.db.save_notice(NoticeRecord(id="two", raw_text=text, status="queued", created_at=LATER))
    await run_notice(st, "two", LATER)
    n = st.db.get_notice("two")
    guard = next(t for t in n.trace if t.key == "guard")
    assert n.status == "done", n.message
    assert all(w.end >= LATER for w in n.structured.windows)
    assert guard.data["dropped_windows"]


def test_implausible_dates_warn():
    now = datetime(2026, 11, 29, tzinfo=BKK)
    far = [TimeWindow(start=now + timedelta(days=200), end=now + timedelta(days=200, hours=1))]
    old = [TimeWindow(start=now - timedelta(days=400), end=now - timedelta(days=400) + timedelta(hours=1))]
    assert implausible_dates(far, now) and implausible_dates(old, now)
    assert not implausible_dates([TimeWindow(start=now, end=now + timedelta(hours=2))], now)


def _done_notice(nid: str, end: datetime, hid: str) -> NoticeRecord:
    s = NoticeStructured(agency="กปน.", category="water", effect="no_water", title="t", reason=None,
                         windows=[TimeWindow(start=end - timedelta(hours=8), end=end)], areas=[])
    imp = Impact(household_id=hid, level="high", confidence=0.9, reasons=["r"])
    plan = HouseholdPlan(household_id=hid, headline="h", summary="", actions=[PlannedAction(
        title="a", detail="", anchor="night_before", offset_minutes=0, addresses=["household"], priority="important",
        at=end - timedelta(hours=10))])
    return NoticeRecord(id=nid, raw_text="x", status="done", created_at=end, structured=s, impacts=[imp], plans=[plan])


def test_calendar_skips_expired_notices_but_ics_keeps_recent_history():
    h = make_household(id="h")
    now = datetime(2026, 12, 10, tzinfo=BKK)
    notices = [_done_notice("past", now - timedelta(days=3), "h"), _done_notice("ahead", now + timedelta(days=1), "h"),
               _done_notice("ancient", now - timedelta(days=60), "h")]
    assert {e.notice_id for e in all_events_for_household(notices, h, now)} == {"ahead"}
    kept = all_events_for_household(notices, h, now, keep_ended=timedelta(days=30))
    assert {e.notice_id for e in kept} == {"ahead", "past"}
    assert is_expired(notices[0].structured, now) and not is_expired(notices[1].structured, now)


async def test_google_sync_leaves_events_of_expired_notices(tmp_path):
    import respx
    from httpx import Response

    from app.calendar.google import GoogleCalendar
    from app.config import Settings
    from app.db import Database

    db = Database(tmp_path / "g.db")
    g = GoogleCalendar(Settings(llm_provider="fake", token_enc_key="", google_client_id="x", google_client_secret="y"), db)
    db.upsert_delivery("past:h:banner:2026-12-01", "h", "e1", "hash", "synced")
    db.upsert_delivery("gone:h:banner:2026-12-20", "h", "e2", "hash", "synced")

    async def token(c, hid):
        return "tok", "cal"

    g._access_token = token
    with respx.mock(assert_all_called=False) as mock:
        delete = mock.delete(url__regex=r".*/events/.*").mock(return_value=Response(204))
        stats = await g.sync("h", [], {}, frozen_notices={"past"})
    assert stats["deleted"] == 1 and delete.call_count == 1
    assert set(db.deliveries_for("h")) == {"past:h:banner:2026-12-01"}


def test_duplicate_notice_returns_previous_result_without_llm():
    from app.main import app, state

    fake = FakeProvider()
    state._router = type("R", (), {"generate_json": None})  # any LLM use would crash this test
    text = "การประปานครหลวง ประกาศซ้ำทดสอบ น้ำไม่ไหล ถนนลาดพร้าว 2 ธันวาคม 2569"
    from app.pipeline.preprocess import clean_text

    state.db.save_notice(NoticeRecord(id="dup-original", raw_text=text, status="done", created_at=datetime.now(BKK),
                                      content_hash=content_hash(clean_text(text))))
    r = TestClient(app).post("/api/notices", json={"text": text + "  "}, headers={"authorization": "Bearer test-admin-token"})
    assert r.status_code == 202 and r.json() == {"id": "dup-original", "duplicate": True}
    assert fake.calls == []
    state._router = None
    state.db.delete_notice("dup-original")
