from datetime import datetime, timedelta

import httpx
import pytest

from app.config import Settings
from app.db import Database
from app.pipeline.sources import FeedItem, parse_longdo, parse_mea, parse_mwa, thai_datetime
from app.pipeline.understand import BKK
from app.state import AppState
from app.sync import Syncer

NOW = datetime(2026, 11, 29, 23, 45, tzinfo=BKK)

MWA = """<br />
<b>Notice</b>:  Undefined index: branch_param in <b>/opt/x.php</b> on line <b>13</b><br />
[{"startdate":"29 พ.ย. 2569 22:30","finishdate":"30 พ.ย. 2569 01:00","latitude":"13.744","longtitude":"100.547",
  "impactbranch":"แม้นศรี","reason":"ท่อแตกรั่ว","impactarea":"น้ำไม่ไหล ถนนเพลินจิต จากแยกราชประสงค์ ถึง แยกชิดลม",
  "areaname":"ถนนเพลินจิต","pipesize":"300"},
 {"startdate":"28 พ.ย. 2569 20:30","finishdate":"29 พ.ย. 2569 01:00","latitude":"13.744","longtitude":"100.547",
  "impactbranch":"แม้นศรี","reason":"ท่อแตกรั่ว","impactarea":"จบไปแล้ว","areaname":"ซอยเก่า"},
 {"startdate":"30 พ.ย. 2569 09:00","finishdate":"30 พ.ย. 2569 12:00","latitude":"14.02","longtitude":"100.52",
  "impactbranch":"นนทบุรี","reason":"ซ่อมท่อ","impactarea":"นอกกรุงเทพฯ","areaname":"ปากเกร็ด"}]"""

MEA = """<table><tr><th>วัน/เวลา</th></tr>
<tr class="pwot_date-list">
  <!-- <td>&nbsp;</td> -->
  <td>30 พ.ย. 2569  - 30 พ.ย. 2569
    <div class="small">09:30น. - 14:30น.</div></td>
  <td>ถนนคุ้มเกล้า หมู่บ้านปาริชาติ ( 99/202 ถึง 99/243 )
    <div class="small"> กรุงเทพมหานคร </div></td>
</tr>
<tr class="pwot_date-list">
  <td>30 พ.ย. 2569  - 30 พ.ย. 2569 <div class="small">09:00น. - 12:00น.</div></td>
  <td>ถนนเทพารักษ์ <div class="small">สมุทรปราการ</div></td>
</tr></table>"""

LONGDO = [
    {"eid": "1", "title": "ถนนปิด ถนนราชพฤกษ์ ขาออก", "description": "ปิดสะพาน", "latitude": "13.78", "longitude": "100.45",
     "start": "2026-11-26 07:37:52", "stop": "2026-11-30 08:37:52"},
    {"eid": "2", "title": "อุบัติเหตุ ดินแดง", "description": "รถชน", "latitude": "13.76", "longitude": "100.55",
     "start": "2026-11-29 23:00:00", "stop": "2026-11-30 00:00:00"},
    {"eid": "3", "title": "ก่อสร้าง ราชบุรี", "description": "", "latitude": "13.61", "longitude": "99.56",
     "start": "2026-11-29 08:00:00", "stop": "2026-12-05 18:00:00"},
]


def test_thai_datetime_takes_time_from_the_date_or_the_hint():
    assert thai_datetime("28 พ.ย. 2569 20:30") == datetime(2026, 11, 28, 20, 30, tzinfo=BKK)
    assert thai_datetime("1 ธ.ค. 2569", "08:30น.") == datetime(2026, 12, 1, 8, 30, tzinfo=BKK)
    assert thai_datetime("ไม่มีวันที่") is None


def test_mwa_keeps_only_bangkok_jobs_that_have_not_ended():
    items = parse_mwa(MWA)
    assert len(items) == 3
    ok = [i for i in items if i.eligible(NOW)]
    assert len(ok) == 1
    assert "ถนนเพลินจิต" in ok[0].text and "29 พ.ย. 2569 22:30 ถึง 30 พ.ย. 2569 01:00" in ok[0].text


def test_mea_reads_the_table_and_drops_other_provinces():
    items = parse_mea(MEA)
    assert [i.in_bangkok for i in items] == [True, False]
    assert items[0].start == datetime(2026, 11, 30, 9, 30, tzinfo=BKK) and items[0].end == datetime(2026, 11, 30, 14, 30, tzinfo=BKK)
    assert "ถนนคุ้มเกล้า" in items[0].text
    assert parse_mea("<html>layout changed</html>") == []


def test_longdo_keeps_long_or_closure_events_in_bangkok():
    ok = [i.key for i in parse_longdo(LONGDO) if i.eligible(NOW)]
    assert ok == ["1"]  # the 1-hour accident and the Ratchaburi works are left out


class StubSyncer(Syncer):
    def __init__(self, st, items):
        self.items = items
        self.started: list[str] = []
        super().__init__(st, self._start)

    def _start(self, raw, url, origin):
        self.started.append(raw)
        return f"n{len(self.started)}"

    async def _fetch(self, sid, now):
        if isinstance(self.items, Exception):
            raise self.items
        return self.items


def item(key: str, hours: float = 5) -> FeedItem:
    start = datetime.now(BKK) + timedelta(hours=1)
    return FeedItem(source="mea", key=key, title=key, text=f"ประกาศ {key}", url=None, start=start,
                    end=start + timedelta(hours=hours), in_bangkok=True)


@pytest.fixture
def st(tmp_path):
    s = Settings(database_path=tmp_path / "s.db", sync_max_new_per_run=2)
    return AppState(settings=s, db=Database(s.database_path), osm=None, google=None)


async def test_new_items_go_to_the_pipeline_once_and_the_rest_wait(st):
    sy = StubSyncer(st, [item("a"), item("b"), item("c")])
    rec = await sy.run("mea", "กดเอง")
    assert rec["ok"] and rec["new"] == 2 and rec["waiting"] == 1 and rec["eligible"] == 3
    rec = await sy.run("mea")
    assert rec["new"] == 1 and rec["waiting"] == 0
    rec = await sy.run("mea")
    assert rec["new"] == 0
    assert len(sy.started) == 3
    assert [r["new"] for r in st.db.list_sync_runs()] == [0, 1, 2]


async def test_failed_pull_is_recorded_and_shown(st):
    sy = StubSyncer(st, httpx.ConnectError("down"))
    rec = await sy.run("longdo")
    assert not rec["ok"] and rec["error"] == "เชื่อมต่อแหล่งข้อมูลไม่ได้"
    src = next(s for s in sy.status(datetime.now(BKK))["sources"] if s["id"] == "longdo")
    assert src["status"] == "error" and src["error"] == rec["error"]


async def test_due_follows_each_feed_interval_and_auto_switch(st):
    sy = StubSyncer(st, [])
    assert set(sy.due(datetime.now(BKK))) == {"air4thai", "mwa", "mea", "longdo"}
    await sy.run("mea")
    assert "mea" not in sy.due(datetime.now(BKK))
    assert "mea" in sy.due(datetime.now(BKK) + timedelta(minutes=61))
    sy.set_auto(False)
    status = sy.status(datetime.now(BKK))
    assert status["auto"] is False and all(s["next_run"] is None for s in status["sources"])
