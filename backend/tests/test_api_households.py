"""Per-household access: a household token opens only its own household; others look like they do not exist."""

import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app, state
from app.models import HouseholdPlan, Impact, NoticeRecord, NoticeStructured, PlannedAction, TimeWindow
from app.pipeline.understand import BKK

ADMIN = {"authorization": "Bearer test-admin-token"}


def body(name: str, lat: float, needs: list[str]) -> dict:
    return {"name": name, "lat": lat, "lng": 100.61, "district": "วังทองหลาง", "road": "ลาดพร้าว", "soi_number": 112,
            "needs": needs}


@pytest.fixture
def client():
    from app import main

    for limiter in (main._signup_limit, main._ai_limit, main._map_limit, main._suggest_limit):
        limiter._hits.clear()
    return TestClient(app)


@pytest.fixture
def two(client):
    a = client.post("/api/households", json=body("บ้านเอ ลับมาก", 13.7811, ["infant"])).json()
    b = client.post("/api/households", json=body("บ้านบี ลับมาก", 13.7999, ["oxygen_concentrator"])).json()
    return a, b


def tok(h: dict) -> dict:
    return {"x-household-token": h["ics_token"]}


def test_signup_returns_token_and_no_one_can_list_households(client, two):
    a, _ = two
    assert a["ics_token"]
    for headers in ({}, tok(a), ADMIN):
        assert client.get("/api/households", headers=headers).status_code == 405


def test_admin_dashboard_is_aggregate_only(client, two):
    a, _ = two
    assert client.get("/api/admin/dashboard").status_code == 401
    assert client.get("/api/admin/dashboard", headers=tok(a)).status_code == 401
    r = client.get("/api/admin/dashboard", headers=ADMIN)
    assert r.status_code == 200
    d = r.json()
    assert d["households"]["total"] >= 2
    assert any(v["need"] == "oxygen_concentrator" for v in d["households"]["vulnerable"])
    assert "ลับมาก" not in r.text and a["ics_token"] not in r.text
    assert len(d["upcoming"]) == 7


def test_owner_can_read_update_delete_own(client, two):
    a, _ = two
    assert client.get(f"/api/households/{a['id']}", headers=tok(a)).status_code == 200
    r = client.put(f"/api/households/{a['id']}", headers=tok(a), json=body("บ้านเอ ใหม่", 13.7811, ["infant"]))
    assert r.status_code == 200 and r.json()["name"] == "บ้านเอ ใหม่"
    assert client.delete(f"/api/households/{a['id']}", headers=tok(a)).status_code == 204


@pytest.mark.parametrize("method,suffix", [
    ("get", ""), ("put", ""), ("delete", ""), ("get", "/events"), ("get", "/feed"), ("get", "/feed/n1"),
    ("post", "/google/sync"), ("post", "/google/start"),
])
def test_other_household_is_404(client, two, method, suffix):
    a, b = two
    payload = body("แฮ็ก", 13.7, []) if method == "put" else None
    for headers in (tok(a), {}, {"x-household-token": "guess"}):
        r = client.request(method, f"/api/households/{b['id']}{suffix}", headers=headers, json=payload)
        assert r.status_code == 404, (method, suffix, headers)
    assert client.get(f"/api/households/{b['id']}", headers=tok(b)).status_code == 200


def test_ics_needs_the_households_own_token(client, two):
    a, b = two
    assert client.get(f"/api/households/{b['id']}/calendar.ics", params={"token": a["ics_token"]}).status_code == 404
    assert client.get(f"/api/households/{b['id']}/calendar.ics", params={"token": b["ics_token"]}).status_code == 200


def test_feed_contains_only_own_impact_and_plan(client, two):
    a, b = two
    now = datetime.now(BKK)
    s = NoticeStructured(agency="กปน.", category="water", effect="no_water", title="น้ำไม่ไหล ลาดพร้าว", reason=None,
                         windows=[TimeWindow(start=now + timedelta(days=1), end=now + timedelta(days=1, hours=8))], areas=[])
    impacts = [Impact(household_id=h["id"], level="high", confidence=0.9, reasons=[f"เหตุผลของ {h['name']}"]) for h in (a, b)]
    plans = [HouseholdPlan(household_id=h["id"], headline=f"แผนของ {h['name']}", summary="", actions=[
        PlannedAction(title=f"ทำสิ่งนี้ {h['name']}", detail="", anchor="night_before", offset_minutes=0,
                      addresses=["household"], priority="important", at=now)]) for h in (a, b)]
    state.db.save_notice(NoticeRecord(id="n-feed", raw_text="ข้อความดิบลับ", status="done", created_at=now,
                                      structured=s, impacts=impacts, plans=plans, trace=[]))
    r = client.get(f"/api/households/{a['id']}/feed", headers=tok(a))
    assert r.status_code == 200
    text = json.dumps(r.json(), ensure_ascii=False)
    assert "แผนของ บ้านเอ" in text
    for leaked in (b["id"], b["name"], str(b["lat"]), "oxygen_concentrator", b["ics_token"], "ข้อความดิบลับ", "trace"):
        assert leaked not in text, leaked
    item = client.get(f"/api/households/{a['id']}/feed/n-feed", headers=tok(a)).json()
    assert item["plan"]["headline"] == "แผนของ บ้านเอ ลับมาก"
    state.db.delete_notice("n-feed")


def test_ics_token_is_redacted_from_access_log():
    import logging

    from app.logredact import RedactTokens

    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s"', ("1.2.3.4", "GET", "/api/x/calendar.ics?token=SECRET&download=1"), None)
    RedactTokens().filter(rec)
    assert "SECRET" not in rec.getMessage()


def test_signup_is_rate_limited(client):
    codes = [client.post("/api/households", json=body(f"บ้าน {i}", 13.78, [])).status_code for i in range(22)]
    assert codes[:20] == [201] * 20 and codes[-1] == 429


def test_place_search_is_public_and_rate_limited(client, monkeypatch):
    calls = []

    async def nominatim(q, limit=5):
        calls.append(q)
        return [{"name": f"{q}, กรุงเทพมหานคร", "lat": 13.70, "lng": 100.5, "type": "place/x"}]

    async def photon(q, limit=5):
        return [{"name": f"{q} (photon)", "lat": 13.75, "lng": 100.5, "type": "place/x", "source": "photon"}]

    monkeypatch.setattr(state.osm, "search_place", nominatim)
    monkeypatch.setattr(state.osm, "photon_search", photon)
    monkeypatch.setattr(state.osm, "suggest_roads", lambda q, limit=4: [])
    r = client.get("/api/places/search", params={"q": "แยกลำสาลี"})
    assert r.status_code == 200 and r.json()["results"][0]["lat"] == 13.75
    assert calls == []  # typing never reaches Nominatim
    client.get("/api/places/search", params={"q": "แยกลำสาลี", "submit": 1})
    assert calls == ["แยกลำสาลี"]
    assert client.get("/api/places/search", params={"q": "ก"}).status_code == 422
    codes = [client.get("/api/places/search", params={"q": "สยาม", "submit": 1}).status_code for _ in range(25)]
    assert 429 in codes
