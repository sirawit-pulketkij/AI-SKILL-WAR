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
create table if not exists line_pair_codes (
  code text primary key, household_id text not null, expires_at text not null, used_at text
);
create table if not exists line_groups (
  group_id text primary key, household_id text not null, group_name text, active integer not null,
  linked_at text not null, left_at text
);
create table if not exists line_members (
  group_id text not null, user_id text not null, display_name text, updated_at text not null,
  primary key (group_id, user_id)
);
create table if not exists line_alerts (
  id text primary key, household_id text not null, notice_id text not null, kind text not null,
  send_at text not null, status text not null, payload text not null, group_id text,
  attempts integer not null default 0, error text, sent_at text,
  acked_by text, acked_at text, help_by text, help_at text, created_at text not null,
  unique (household_id, notice_id, kind)
);
create index if not exists line_alerts_due on line_alerts(status, send_at);
"""


def utc_iso(t: datetime) -> str:
    """Every LINE time is stored as UTC ISO text, so string order is time order."""
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat()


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

    def _changed(self, sql: str, args: tuple = ()) -> int:
        """Run one write and return how many rows it changed (used for atomic claims)."""
        with self._lock:
            cur = self._conn.execute(sql, args)
            self._conn.commit()
            return cur.rowcount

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
        self._exec("delete from line_pair_codes where household_id = ?", (hid,))
        self._exec("delete from line_alerts where household_id = ?", (hid,))
        for r in self._exec("select group_id from line_groups where household_id = ?", (hid,)):
            self._exec("delete from line_members where group_id = ?", (r["group_id"],))
        self._exec("delete from line_groups where household_id = ?", (hid,))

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
        self.cancel_notice_line_alerts(nid)

    def cancel_notice_line_alerts(self, nid: str) -> None:
        self._exec("update line_alerts set status = 'cancelled' where notice_id = ? and status = 'pending'", (nid,))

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


    # LINE: pairing codes
    def create_pair_code(self, code: str, hid: str, expires_at: datetime) -> bool:
        """Store a new one-time code and drop the household's older unused codes. False if the code is taken."""
        if self._exec("select 1 from line_pair_codes where code = ? and used_at is null", (code,)):
            return False
        self._exec("delete from line_pair_codes where household_id = ? or used_at is not null and expires_at < ?",
                   (hid, utc_iso(datetime.now(timezone.utc))))
        self._exec("insert or replace into line_pair_codes(code, household_id, expires_at, used_at) values (?,?,?,null)",
                   (code, hid, utc_iso(expires_at)))
        return True

    def take_pair_code(self, code: str, now: datetime) -> str | None:
        """Use a code once: the household id if the code was unused and unexpired, else None."""
        if not self._changed("update line_pair_codes set used_at = ? where code = ? and used_at is null and expires_at > ?",
                             (utc_iso(now), code, utc_iso(now))):
            return None
        rows = self._exec("select household_id from line_pair_codes where code = ?", (code,))
        return rows[0]["household_id"] if rows else None

    # LINE: groups and members
    def link_group(self, group_id: str, hid: str, name: str | None, now: datetime) -> None:
        """One household = one active group; linking a new group turns the old one inactive."""
        with self._lock:
            self._conn.execute("update line_groups set active = 0, left_at = coalesce(left_at, ?) "
                               "where household_id = ? and group_id != ? and active = 1", (utc_iso(now), hid, group_id))
            self._conn.execute("insert or replace into line_groups(group_id, household_id, group_name, active, linked_at, left_at) "
                               "values (?,?,?,1,?,null)", (group_id, hid, name, utc_iso(now)))
            self._conn.commit()

    def get_line_group(self, group_id: str) -> dict | None:
        rows = self._exec("select * from line_groups where group_id = ?", (group_id,))
        return dict(rows[0]) if rows else None

    def latest_line_group(self, hid: str) -> dict | None:
        """The active group if any, otherwise the most recently linked one (to show 'the bot left')."""
        rows = self._exec("select * from line_groups where household_id = ? order by active desc, linked_at desc limit 1", (hid,))
        return dict(rows[0]) if rows else None

    def set_line_group_inactive(self, group_id: str, now: datetime) -> None:
        self._exec("update line_groups set active = 0, left_at = ? where group_id = ?", (utc_iso(now), group_id))

    def upsert_line_member(self, group_id: str, user_id: str, display_name: str | None) -> None:
        self._exec("insert into line_members(group_id, user_id, display_name, updated_at) values (?,?,?,?) "
                   "on conflict(group_id, user_id) do update set display_name = coalesce(excluded.display_name, display_name), "
                   "updated_at = excluded.updated_at",
                   (group_id, user_id, display_name, utc_iso(datetime.now(timezone.utc))))

    def get_line_member(self, group_id: str, user_id: str) -> dict | None:
        rows = self._exec("select * from line_members where group_id = ? and user_id = ?", (group_id, user_id))
        return dict(rows[0]) if rows else None

    # LINE: scheduled alerts
    def upsert_line_alert(self, alert_id: str, hid: str, nid: str, kind: str, send_at: datetime, payload: dict) -> None:
        """Create the alert once per (household, notice, kind); a pending one gets the new time and content,
        one already sent (or being sent) is left alone, a cancelled one comes back as pending."""
        self._exec(
            "insert into line_alerts(id, household_id, notice_id, kind, send_at, status, payload, created_at) "
            "values (?,?,?,?,?, 'pending', ?, ?) on conflict(household_id, notice_id, kind) do update set "
            "send_at = excluded.send_at, payload = excluded.payload, status = 'pending' "
            "where line_alerts.status in ('pending', 'cancelled', 'no_group')",
            (alert_id, hid, nid, kind, utc_iso(send_at), dumps(payload), utc_iso(datetime.now(timezone.utc))),
        )

    def cancel_line_alerts(self, hid: str, nid: str, keep_kinds: set[str] = frozenset()) -> int:
        rows = self._exec("select kind from line_alerts where household_id = ? and notice_id = ? and status = 'pending'", (hid, nid))
        n = 0
        for r in rows:
            if r["kind"] not in keep_kinds:
                n += self._changed("update line_alerts set status = 'cancelled' where household_id = ? and notice_id = ? "
                                   "and kind = ? and status = 'pending'", (hid, nid, r["kind"]))
        return n

    def line_alerts_for(self, hid: str, statuses: tuple[str, ...] | None = None) -> list[dict]:
        rows = self._exec("select * from line_alerts where household_id = ? order by send_at", (hid,))
        out = [_alert(r) for r in rows]
        return [a for a in out if statuses is None or a["status"] in statuses]

    def get_line_alert(self, alert_id: str) -> dict | None:
        rows = self._exec("select * from line_alerts where id = ?", (alert_id,))
        return _alert(rows[0]) if rows else None

    def due_line_alerts(self, now: datetime, limit: int = 50) -> list[dict]:
        rows = self._exec("select * from line_alerts where status = 'pending' and send_at <= ? order by send_at limit ?",
                          (utc_iso(now), limit))
        return [_alert(r) for r in rows]

    def claim_line_alert(self, alert_id: str) -> bool:
        """SQLite stand-in for FOR UPDATE SKIP LOCKED: only the caller that flips pending → sending may send."""
        return self._changed("update line_alerts set status = 'sending', attempts = attempts + 1 "
                             "where id = ? and status = 'pending'", (alert_id,)) == 1

    def update_line_alert(self, alert_id: str, **fields) -> None:
        allowed = {"status", "send_at", "group_id", "error", "sent_at", "acked_by", "acked_at", "help_by", "help_at"}
        cols = {k: (utc_iso(v) if isinstance(v, datetime) else v) for k, v in fields.items() if k in allowed}
        if cols:
            self._exec(f"update line_alerts set {', '.join(f'{k} = ?' for k in cols)} where id = ?", (*cols.values(), alert_id))

    def recover_sending_line_alerts(self) -> int:
        """After a restart, alerts caught mid-send go back to pending; the LINE retry key stops a double send."""
        return self._changed("update line_alerts set status = 'pending' where status = 'sending'")

    def next_line_alerts(self) -> list[dict]:
        """Demo trigger: the earliest unsent alert of every (household, notice); 'no_group' ones get another try."""
        rows = self._exec("select * from line_alerts where status in ('pending', 'no_group') order by send_at")
        out: dict[tuple[str, str], dict] = {}
        for r in rows:
            out.setdefault((r["household_id"], r["notice_id"]), _alert(r))
        return list(out.values())

    def reschedule_line_alert(self, alert_id: str, send_at: datetime) -> None:
        self._exec("update line_alerts set send_at = ? where id = ? and status = 'pending'", (utc_iso(send_at), alert_id))


def _alert(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["payload"] = json.loads(d["payload"])
    return d


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
