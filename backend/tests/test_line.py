"""LINE family group: send-time rules, message wording, pairing, webhook, sender and postbacks. No network."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.line import messages as M
from app.line import service
from app.line.client import LineError, valid_signature
from app.line.schedule import plan_sends
from app.main import app, state
from app.models import HouseholdPlan, Impact, NoticeRecord, NoticeStructured, PlannedAction, TimeWindow
from app.pipeline.understand import BKK
from tests.conftest import make_household


def at(day: int, hh: int, mm: int = 0) -> datetime:
    return datetime(2026, 12, day, hh, mm, tzinfo=BKK)


def win(s: datetime, e: datetime, all_day: bool = False) -> list[TimeWindow]:
    return [TimeWindow(start=s, end=e, all_day=all_day)]


# ---------- send times come from the household settings ----------

def test_first_message_night_before_at_reminder_time_and_morning_reminder():
    h = make_household()
    sends = plan_sends(h, win(at(2, 9), at(2, 17)), at(1, 10))
    assert sends == {"first": at(1, 20), "morning:2026-12-02": at(2, 7)}


def test_custom_settings_drive_every_time():
    h = make_household(reminder_time="19:00", morning_reminder_time="06:30")
    sends = plan_sends(h, win(at(2, 9), at(2, 17)), at(1, 10))
    assert sends == {"first": at(1, 19), "morning:2026-12-02": at(2, 6, 30)}


def test_past_reminder_sends_now_but_quiet_hours_wait_for_quiet_end():
    h = make_household()
    assert plan_sends(h, win(at(2, 9), at(2, 17)), at(1, 21))["first"] == at(1, 21)  # passed 20:00 → now
    late = plan_sends(h, win(at(2, 9), at(2, 17)), at(1, 23, 30))
    assert late["first"] == at(2, 6)  # inside 22:00–06:00 → 06:00
    assert "morning:2026-12-02" not in late  # 07:00 is too close to the first message


def test_quiet_hours_never_push_a_warning_past_the_start():
    h = make_household()
    sends = plan_sends(h, win(at(2, 5), at(2, 8)), at(1, 23, 30))
    assert sends == {"first": at(1, 23, 30)}  # 06:00 would be after 05:00, so send now; no morning after the start


def test_reminder_inside_custom_quiet_hours_moves_to_quiet_end():
    h = make_household(reminder_time="21:00", quiet_start="21:00", quiet_end="06:30")
    assert plan_sends(h, win(at(2, 13), at(2, 17)), at(1, 10))["first"] == at(2, 6, 30)


def test_multi_day_all_day_gets_a_morning_reminder_each_day_and_ended_gets_nothing():
    h = make_household()
    sends = plan_sends(h, win(at(2, 0), at(4, 0), all_day=True), at(1, 10))
    assert set(sends) == {"first", "morning:2026-12-02", "morning:2026-12-03"}
    assert plan_sends(h, win(at(1, 1), at(1, 3)), at(1, 10)) == {}


# ---------- message wording ----------

@pytest.mark.parametrize("hh,mm,want", [
    (9, 0, "เช้า 9 โมง"), (17, 0, "เย็น 5 โมง"), (13, 30, "บ่ายโมงครึ่ง"), (12, 0, "เที่ยงวัน"),
    (20, 0, "2 ทุ่ม"), (2, 0, "ตี 2"), (0, 0, "เที่ยงคืน"), (14, 15, "บ่าย 2 โมง 15 นาที"),
])
def test_spoken_time(hh, mm, want):
    assert M.spoken_time(at(2, hh, mm)) == want


def test_spoken_window():
    assert M.spoken_window(at(2, 9), at(2, 17), False, at(1, 0).date()) == "พรุ่งนี้ เช้า 9 โมง ถึง เย็น 5 โมง"
    assert M.spoken_window(at(1, 0), at(2, 0), True, at(1, 0).date()) == "วันนี้ ทั้งวัน"


def test_plain_replaces_agency_abbreviations_and_drops_links():
    out = M.plain("กปน. แจ้ง ดูที่ https://mwa.co.th/x และ กฟน. www.mea.or.th")
    assert "กปน" not in out and "กฟน" not in out and "http" not in out and "www" not in out
    assert "การประปา" in out and "การไฟฟ้า" in out


def _payload(**kw) -> dict:
    base = {"title": "น้ำไม่ไหล", "category": "water", "effect": "no_water", "level": "high", "urgent": False,
            "windows": [{"start": at(2, 9).isoformat(), "end": at(2, 17).isoformat(), "all_day": False}],
            "actions": ["รองน้ำใส่ถัง 60 ลิตร ตามที่ กปน. แนะนำ https://mwa.co.th", "ต้มน้ำ"]}
    base.update(kw)
    return base


def _texts(node) -> list[dict]:
    if isinstance(node, dict):
        out = [node] if node.get("type") == "text" else []
        for v in node.values():
            out += _texts(v)
        return out
    if isinstance(node, list):
        return [t for v in node for t in _texts(v)]
    return []


def test_first_message_is_large_named_spoken_and_linkless():
    msg = M.first_message(_payload(), "a1", "แม่", at(1, 20))
    texts = _texts(msg["contents"])
    assert texts[0]["text"].startswith("ถึงแม่")
    assert all(t["size"] in ("xl", "xxl", "3xl", "lg") for t in texts)
    assert sum(t["size"] in ("xl", "xxl") for t in texts) >= len(texts) - 1  # only the source line is lg
    dump = json.dumps(msg, ensure_ascii=False)
    assert "พรุ่งนี้ เช้า 9 โมง ถึง เย็น 5 โมง" in dump
    assert "💧 น้ำประปาไม่ไหล" in dump  # icon always with a word
    assert "❗ เรื่องสำคัญ" in dump  # level spelled out, not colour only
    assert "09:00" not in dump and "http" not in dump and "กปน" not in dump and "uri" not in dump
    data = [b["action"]["data"] for b in msg["contents"]["footer"]["contents"]]
    assert data == ["ack:a1", "help:a1"]


def test_empty_call_name_and_morning_message():
    msg = M.morning_message(_payload(), "a2", "", at(2, 7))
    dump = json.dumps(msg, ensure_ascii=False)
    assert "ถึงทุกคนในบ้าน" in dump and "วันนี้ เช้า 9 โมง ถึง เย็น 5 โมง" in dump


# ---------- pairing code parsing ----------

def test_find_code_forgives_spacing_and_thai_digits():
    assert service.find_code("เชื่อมบ้าน 482913") == "482913"
    assert service.find_code("เชื่อมบ้าน482 913") == "482913"
    assert service.find_code("เชื่อมบ้าน ๔๘๒๙๑๓") == "482913"
    assert service.find_code("โทร 0812345678") is None
    assert service.wants_pairing("482913") and service.wants_pairing("เชื่อม บ้าน 1")
    assert not service.wants_pairing("กินข้าวยัง 123456 บาท")


def test_signature():
    body = b'{"events":[]}'
    sig = base64.b64encode(hmac.new(b"sec", body, hashlib.sha256).digest()).decode()
    assert valid_signature("sec", body, sig)
    assert not valid_signature("sec", body, "nope") and not valid_signature("", body, sig)


# ---------- API, webhook and sender ----------

class FakeLine:
    def __init__(self):
        self.replies: list[tuple[str, list[dict]]] = []
        self.pushes: list[tuple[str, list[dict], str | None]] = []
        self.fail: LineError | None = None

    async def reply(self, token, messages):
        self.replies.append((token, messages))

    async def push(self, to, messages, retry_key=None):
        if self.fail:
            raise self.fail
        self.pushes.append((to, messages, retry_key))

    async def group_summary(self, group_id):
        return {"groupId": group_id, "groupName": f"ครอบครัว {group_id}"}

    async def group_member_profile(self, group_id, user_id):
        return {"userId": user_id, "displayName": f"คุณ {user_id}"}


@pytest.fixture
def fake(monkeypatch):
    f = FakeLine()
    monkeypatch.setattr(state, "line", f)
    from app import main
    main._pair_limit._hits.clear()
    main._signup_limit._hits.clear()
    service._bad_tries.clear()
    return f


@pytest.fixture
def client():
    return TestClient(app)


def _house(client, **kw) -> dict:
    body = {"name": "บ้านแม่", "lat": 13.7811, "lng": 100.61, "district": "วังทองหลาง", "road": "ลาดพร้าว",
            "soi_number": 112, "needs": ["elderly"], "elder_call_name": "แม่", **kw}
    r = client.post("/api/households", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def tok(h):
    return {"x-household-token": h["ics_token"]}


def _text_event(group, text, user="U1", eid=None):
    return {"type": "message", "replyToken": "rt", "webhookEventId": eid or f"e-{group}-{text}-{datetime.now().timestamp()}",
            "source": {"type": "group", "groupId": group, "userId": user}, "message": {"type": "text", "text": text}}


def test_pair_code_needs_the_household_key(client, fake):
    h = _house(client)
    assert client.post(f"/api/households/{h['id']}/line/pair-code").status_code == 404
    assert client.get(f"/api/households/{h['id']}/line/status").status_code == 404
    r = client.post(f"/api/households/{h['id']}/line/pair-code", headers=tok(h))
    assert r.status_code == 201
    assert len(r.json()["code"]) == 6 and r.json()["command"] == f"เชื่อมบ้าน {r.json()['code']}"
    s = client.get(f"/api/households/{h['id']}/line/status", headers=tok(h)).json()
    assert s["group"] is None and s["upcoming"] == []


def test_webhook_rejects_bad_signature(client, monkeypatch):
    monkeypatch.setattr(state.settings, "line_channel_secret", "sec")
    body = json.dumps({"events": []}).encode()
    assert client.post("/api/line/webhook", content=body, headers={"x-line-signature": "bad"}).status_code == 401
    assert client.post("/line/webhook", content=body).status_code == 401
    sig = base64.b64encode(hmac.new(b"sec", body, hashlib.sha256).digest()).decode()
    assert client.post("/api/line/webhook", content=body, headers={"x-line-signature": sig}).status_code == 200


async def test_pairing_flow_one_group_per_household_and_leave(client, fake):
    h = _house(client)
    await service.handle_events(state, [{"type": "join", "replyToken": "rt", "webhookEventId": "j1",
                                         "source": {"type": "group", "groupId": "G1"}}])
    assert "เชื่อมบ้าน" in fake.replies[-1][1][0]["text"]

    await service.handle_events(state, [_text_event("G1", "เชื่อมบ้าน 000000")])
    assert "รหัสใหม่" in fake.replies[-1][1][0]["text"]  # wrong code: polite, ask for a new one

    code = client.post(f"/api/households/{h['id']}/line/pair-code", headers=tok(h)).json()["code"]
    await service.handle_events(state, [_text_event("G1", f"เชื่อมบ้าน {code[:3]} {code[3:]}")])
    assert "เชื่อมกลุ่มนี้กับ บ้านแม่ แล้ว" in fake.replies[-1][1][0]["text"]
    s = client.get(f"/api/households/{h['id']}/line/status", headers=tok(h)).json()
    assert s["group"]["name"] == "ครอบครัว G1" and s["group"]["active"] is True
    assert state.db.get_line_member("G1", "U1")["display_name"] == "คุณ U1"

    await service.handle_events(state, [_text_event("G9", f"เชื่อมบ้าน {code}")])
    assert "รหัสใหม่" in fake.replies[-1][1][0]["text"]  # one-time code

    code2 = client.post(f"/api/households/{h['id']}/line/pair-code", headers=tok(h)).json()["code"]
    await service.handle_events(state, [_text_event("G2", f"เชื่อมบ้าน {code2}")])
    assert state.db.get_line_group("G1")["active"] == 0 and state.db.get_line_group("G2")["active"] == 1

    await service.handle_events(state, [{"type": "leave", "webhookEventId": "l1", "source": {"type": "group", "groupId": "G2"}}])
    s = client.get(f"/api/households/{h['id']}/line/status", headers=tok(h)).json()
    assert s["group"]["active"] is False


async def test_expired_code_is_refused(client, fake):
    h = _house(client)
    code = service.new_pair_code(state, h["id"], now=datetime.now(BKK) - timedelta(minutes=16))["code"]
    await service.handle_events(state, [_text_event("G3", f"เชื่อมบ้าน {code}")])
    assert "หมดอายุ" in fake.replies[-1][1][0]["text"]


async def test_family_chat_stays_silent(client, fake):
    await service.handle_events(state, [_text_event("G4", "กินข้าวกันยัง")])
    assert fake.replies == []


def _notice_for(hid: str, nid: str, start: datetime, end: datetime) -> NoticeRecord:
    s = NoticeStructured(agency="กปน.", category="water", effect="no_water", title="น้ำไม่ไหล ลาดพร้าว", reason=None,
                         windows=[TimeWindow(start=start, end=end)], areas=[])
    plan = HouseholdPlan(household_id=hid, headline="คืนนี้รองน้ำ", summary="", actions=[
        PlannedAction(title="รองน้ำใส่ถัง 60 ลิตร", detail="", anchor="night_before", offset_minutes=0,
                      addresses=["household"], priority="critical", at=start - timedelta(hours=12))])
    n = NoticeRecord(id=nid, raw_text="x", status="done", created_at=datetime.now(BKK), structured=s,
                     impacts=[Impact(household_id=hid, level="high", confidence=0.9, reasons=["ในช่วงซอย"])], plans=[plan])
    state.db.save_notice(n)
    return n


async def test_alerts_are_scheduled_once_rescheduled_sent_and_acknowledged(client, fake):
    h = _house(client)
    code = client.post(f"/api/households/{h['id']}/line/pair-code", headers=tok(h)).json()["code"]
    await service.handle_events(state, [_text_event("G5", f"เชื่อมบ้าน {code}")])

    tomorrow = (datetime.now(BKK) + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    n = _notice_for(h["id"], "n-line", tomorrow, tomorrow.replace(hour=17))
    assert service.schedule_notice(state, n) == 2
    assert service.schedule_notice(state, n) == 2  # same unique key: no duplicates
    rows = state.db.line_alerts_for(h["id"])
    assert sorted(r["kind"] for r in rows) == ["first", f"morning:{tomorrow.date().isoformat()}"]
    first = next(r for r in rows if r["kind"] == "first")
    assert datetime.fromisoformat(first["send_at"]).tzinfo == timezone.utc  # stored as UTC
    assert datetime.fromisoformat(first["send_at"]).astimezone(BKK).hour == 20

    # the household moves its reminder to 19:00 → the unsent alert moves too
    body = {k: v for k, v in client.get(f"/api/households/{h['id']}", headers=tok(h)).json().items()
            if k not in ("id", "ics_token", "google_connected", "google_status", "created_at")}
    body["reminder_time"] = "19:00"
    assert client.put(f"/api/households/{h['id']}", json=body, headers=tok(h)).status_code == 200
    status = client.get(f"/api/households/{h['id']}/line/status", headers=tok(h)).json()
    first_up = next(u for u in status["upcoming"] if u["kind"] == "first")
    assert datetime.fromisoformat(first_up["send_at"]).hour == 19 and first_up["send_at"].endswith("+07:00")

    # due: the sender pushes once to the linked group, with a retry key
    send_time = tomorrow - timedelta(hours=13)
    out = await service.dispatch_due(state, send_time)
    assert out == {"sent": 1}
    to, msgs, key = fake.pushes[-1]
    assert to == "G5" and key == first["id"] and "ถึงแม่" in json.dumps(msgs, ensure_ascii=False)
    assert await service.dispatch_due(state, send_time) == {}  # already sent
    assert not state.db.claim_line_alert(first["id"])

    # a button pressed in another group changes nothing; the right group records who pressed
    await service.handle_events(state, [{"type": "postback", "replyToken": "rt", "webhookEventId": "p1",
                                         "source": {"type": "group", "groupId": "G-other", "userId": "U7"},
                                         "postback": {"data": f"ack:{first['id']}"}}])
    assert state.db.get_line_alert(first["id"])["acked_by"] is None
    await service.handle_events(state, [{"type": "postback", "replyToken": "rt", "webhookEventId": "p2",
                                         "source": {"type": "group", "groupId": "G5", "userId": "U7"},
                                         "postback": {"data": f"help:{first['id']}"}}])
    a = state.db.get_line_alert(first["id"])
    assert a["help_by"] == "U7" and "คุณ U7" in fake.replies[-1][1][0]["text"]


async def test_send_without_group_waits_and_server_errors_retry(client, fake):
    h = _house(client)
    start = (datetime.now(BKK) + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    _notice_for(h["id"], "n-line2", start, start.replace(hour=17))
    service.schedule_notice(state, state.db.get_notice("n-line2"))
    due = start - timedelta(hours=13)
    assert await service.dispatch_due(state, due) == {"no_group": 1}

    code = client.post(f"/api/households/{h['id']}/line/pair-code", headers=tok(h)).json()["code"]
    await service.handle_events(state, [_text_event("G6", f"เชื่อมบ้าน {code}")])  # linking revives it
    assert any(a["status"] == "pending" and a["kind"] == "first" for a in state.db.line_alerts_for(h["id"]))

    fake.fail = LineError(500, "down")
    assert await service.dispatch_due(state, due) == {"retry": 1}
    fake.fail = None
    assert await service.dispatch_due(state, due + timedelta(minutes=1)) == {}  # waits before retrying
    assert await service.dispatch_due(state, due + timedelta(minutes=3)) == {"sent": 1}


async def test_rejected_rerun_and_deleted_notice_cancel_pending_alerts(client, fake):
    h = _house(client)
    start = (datetime.now(BKK) + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    n = _notice_for(h["id"], "n-line3", start, start.replace(hour=17))
    service.schedule_notice(state, n)
    n.impacts = [Impact(household_id=h["id"], level="none", confidence=0.9, reasons=[])]
    n.plans = []
    state.db.save_notice(n)
    service.schedule_notice(state, n)  # no longer affected
    assert {a["status"] for a in state.db.line_alerts_for(h["id"])} == {"cancelled"}
