"""The only module that touches SQLite. Rows hold pydantic models as JSON."""

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .models import Household, NoticeRecord

_SCHEMA = """
create table if not exists households (id text primary key, body text not null);
create table if not exists notices (id text primary key, created_at text not null, body text not null);
create table if not exists google_credentials (
  household_id text primary key, enc_refresh_token text not null, calendar_id text, status text not null
);
create table if not exists sync_state (source text primary key, body text not null);
create table if not exists sync_runs (id integer primary key autoincrement, source text not null, body text not null);
create table if not exists deliveries (
  key text primary key, household_id text not null, event_id text not null,
  content_hash text not null, status text not null, updated_at text not null
);
"""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)

    def _exec(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._conn.execute(sql, args)
            rows = cur.fetchall()
            self._conn.commit()
            return rows

    # households
    def save_household(self, h: Household) -> None:
        self._exec("insert or replace into households(id, body) values (?, ?)", (h.id, h.model_dump_json()))

    def get_household(self, hid: str) -> Household | None:
        rows = self._exec("select body from households where id = ?", (hid,))
        return Household.model_validate_json(rows[0]["body"]) if rows else None

    def list_households(self) -> list[Household]:
        rows = self._exec("select body from households")
        return sorted((Household.model_validate_json(r["body"]) for r in rows), key=lambda h: h.created_at)

    def delete_household(self, hid: str) -> None:
        self._exec("delete from households where id = ?", (hid,))
        self._exec("delete from google_credentials where household_id = ?", (hid,))
        self._exec("delete from deliveries where household_id = ?", (hid,))

    # notices
    def save_notice(self, n: NoticeRecord) -> None:
        self._exec(
            "insert or replace into notices(id, created_at, body) values (?, ?, ?)",
            (n.id, n.created_at.isoformat(), n.model_dump_json()),
        )

    def get_notice(self, nid: str) -> NoticeRecord | None:
        rows = self._exec("select body from notices where id = ?", (nid,))
        return NoticeRecord.model_validate_json(rows[0]["body"]) if rows else None

    def list_notices(self, limit: int = 50) -> list[NoticeRecord]:
        rows = self._exec("select body from notices order by created_at desc limit ?", (limit,))
        return [NoticeRecord.model_validate_json(r["body"]) for r in rows]

    def delete_notice(self, nid: str) -> None:
        self._exec("delete from notices where id = ?", (nid,))
        self._exec("delete from deliveries where key like ?", (f"{nid}:%",))

    # google credentials
    def save_google_credentials(self, hid: str, enc_refresh: str, calendar_id: str | None, status: str) -> None:
        self._exec(
            "insert or replace into google_credentials(household_id, enc_refresh_token, calendar_id, status) values (?,?,?,?)",
            (hid, enc_refresh, calendar_id, status),
        )

    def get_google_credentials(self, hid: str) -> dict | None:
        rows = self._exec("select * from google_credentials where household_id = ?", (hid,))
        return dict(rows[0]) if rows else None

    def set_google_status(self, hid: str, status: str) -> None:
        self._exec("update google_credentials set status = ? where household_id = ?", (status, hid))

    # deliveries
    def deliveries_for(self, hid: str) -> dict[str, dict]:
        rows = self._exec("select * from deliveries where household_id = ?", (hid,))
        return {r["key"]: dict(r) for r in rows}

    def upsert_delivery(self, key: str, hid: str, event_id: str, content_hash: str, status: str) -> None:
        self._exec(
            "insert or replace into deliveries(key, household_id, event_id, content_hash, status, updated_at) values (?,?,?,?,?,?)",
            (key, hid, event_id, content_hash, status, datetime.now(timezone.utc).isoformat()),
        )

    def delete_delivery(self, key: str) -> None:
        self._exec("delete from deliveries where key = ?", (key,))

    # live feed sync
    def get_sync_state(self, source: str) -> dict:
        rows = self._exec("select body from sync_state where source = ?", (source,))
        return json.loads(rows[0]["body"]) if rows else {}

    def save_sync_state(self, source: str, body: dict) -> None:
        self._exec("insert or replace into sync_state(source, body) values (?,?)", (source, dumps(body)))

    def add_sync_run(self, source: str, body: dict) -> None:
        self._exec("insert into sync_runs(source, body) values (?,?)", (source, dumps(body)))
        self._exec("delete from sync_runs where id not in (select id from sync_runs order by id desc limit 200)")

    def list_sync_runs(self, limit: int = 30) -> list[dict]:
        return [json.loads(r["body"]) for r in self._exec("select body from sync_runs order by id desc limit ?", (limit,))]


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
