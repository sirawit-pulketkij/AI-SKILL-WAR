/** Local credentials and ids for the snapshot run. Reads .env and the SQLite database read-only; never prints secrets. */

import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");

/** Minimal .env parser: KEY=value, optional quotes, # comments. */
export function readEnv(path) {
  if (!existsSync(path)) return {};
  const env = {};
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/);
    if (!m) continue;
    let v = m[2].trim();
    if (/^(["']).*\1$/.test(v)) v = v.slice(1, -1);
    else v = v.replace(/\s+#.*$/, "");
    env[m[1]] = v;
  }
  return env;
}

function queryDb(dbPath, { householdId, noticeId }) {
  if (!existsSync(dbPath)) return { household: null, noticeId: null, householdNoticeId: null };
  const db = new DatabaseSync(dbPath, { readOnly: true });
  try {
    const row = householdId
      ? db.prepare("select id, body from households where id = ?").get(householdId)
      : db.prepare("select id, body from households order by json_extract(body, '$.created_at') desc limit 1").get();
    let household = null;
    if (row) {
      const body = JSON.parse(row.body);
      household = { id: row.id, name: body.name ?? "", token: body.ics_token ?? "" };
    }

    const newest = noticeId
      ? db.prepare("select id from notices where id = ?").get(noticeId)
      : db.prepare("select id from notices order by created_at desc limit 1").get();

    // For the household view, prefer a notice that produced a plan for this household.
    let householdNoticeId = null;
    if (household) {
      const planned = noticeId
        ? null
        : db.prepare(
            `select n.id from notices n, json_each(n.body, '$.plans') p
             where json_extract(p.value, '$.household_id') = ?
             order by n.created_at desc limit 1`,
          ).get(household.id);
      householdNoticeId = planned?.id ?? newest?.id ?? null;
    }
    return { household, noticeId: newest?.id ?? null, householdNoticeId };
  } finally {
    db.close();
  }
}

/**
 * @param {object} [o]
 * @param {string} [o.envPath]  defaults to <repo>/.env
 * @param {string} [o.dbPath]   defaults to SNAPSHOT_DB_PATH or <repo>/backend/.data/citycal.db
 * @param {Record<string,string|undefined>} [o.env] process env (overrides)
 */
export function loadContext(o = {}) {
  const env = o.env ?? process.env;
  const fileEnv = readEnv(o.envPath ?? resolve(REPO_ROOT, ".env"));
  const dbPath = o.dbPath ?? env.SNAPSHOT_DB_PATH ?? fileEnv.DATABASE_PATH ?? resolve(REPO_ROOT, "backend/.data/citycal.db");
  const adminToken = env.ADMIN_TOKEN || fileEnv.ADMIN_TOKEN || "";
  const data = queryDb(dbPath, { householdId: env.SNAPSHOT_HOUSEHOLD_ID, noticeId: env.SNAPSHOT_NOTICE_ID });

  const missing = [];
  if (!adminToken) missing.push("ADMIN_TOKEN in .env");
  if (!data.household) missing.push("a household (create one at /households/new)");
  if (!data.noticeId) missing.push("a notice run through the pipeline (/admin/notices/new)");

  return {
    dbPath,
    adminToken,
    household: data.household,
    noticeId: data.noticeId,
    householdNoticeId: data.householdNoticeId,
    missing,
    secrets: [adminToken, data.household?.token].filter(Boolean),
  };
}
