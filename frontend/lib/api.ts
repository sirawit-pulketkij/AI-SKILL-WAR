import { adminToken, myHouseholds } from "./auth";

export type Category = "water" | "power" | "road" | "pm25" | "other";
export type Level = "none" | "low" | "medium" | "high";

export interface Members { adults: number; elderly: number; children: number; infants: number }

export interface HouseholdInput {
  name: string; lat: number; lng: number; district: string;
  road: string | null; soi_number: number | null; soi_label?: string | null;
  housing: string; floor: number | null; has_water_tank: boolean; has_water_pump: boolean;
  members: Members; needs: string[]; work_pattern: string; commute_modes: string[]; commute_roads: string[];
  leave_time: string; return_time: string; reminder_time: string; notes: string; ai_needs: string[]; ai_notes: string[];
  morning_reminder_time: string; quiet_start: string; quiet_end: string; elder_call_name: string;
  work_days: number[]; work_start: string | null; work_end: string | null; sleep_start: string | null; sleep_end: string | null;
  backup_power: boolean; backup_oxygen: boolean; water_tank_litres: number | null;
  building_generator: "yes" | "no" | "unknown"; elderly_alone_daytime: boolean;
}

export interface Household extends HouseholdInput {
  id: string; ics_token: string; google_connected: boolean; google_status: string | null; created_at: string;
}

export interface TraceStep {
  key: string; title: string; status: "running" | "ok" | "warn" | "failed" | "skipped";
  started_at: string; ms: number | null; actor: "code" | "ai" | "tool"; provider: string | null; detail: string | null;
  data: unknown;
}

export interface Impact { household_id: string; level: Level; confidence: number; distance_m: number | null; matched_area: number | null; reasons: string[]; urgent: boolean }
export interface PlannedAction { title: string; detail: string; anchor: string; offset_minutes: number; addresses: string[]; priority: "critical" | "important" | "nice"; at: string }
export interface HouseholdPlan { household_id: string; headline: string; summary: string; actions: PlannedAction[]; coverage_repaired: boolean; dropped: string[] }
export interface AreaOut { kind: string; road: string | null; soi_from: number | null; soi_to: number | null; side: string; from_landmark: string | null; to_landmark: string | null; place: string | null; district: string | null; evidence: string }
export interface AreaGeometry { area_index: number; geojson: GeoJSON.Geometry | null; length_m: number | null; confidence: number; method: string; notes: string[] }
export interface NoticeStructured {
  agency: string | null; category: Category; effect: string; title: string; reason: string | null;
  windows: { start: string; end: string; all_day: boolean }[]; areas: AreaOut[]; geometries: AreaGeometry[];
  agency_advice: string[]; pm25_value: number | null; source_url: string | null;
}
export interface NoticeHousehold { name: string; lat: number; lng: number; district: string; needs: string[]; google_connected: boolean }
export interface Notice {
  id: string; raw_text: string; clean_text: string | null; source_url: string | null;
  status: "queued" | "running" | "done" | "rejected" | "failed"; message: string | null; created_at: string;
  structured: NoticeStructured | null; impacts: Impact[]; plans: HouseholdPlan[]; trace: TraceStep[];
  households: Record<string, NoticeHousehold>;
}
export interface NoticeSummary { id: string; status: Notice["status"]; created_at: string; message: string | null; title: string; category: Category | null; affected: number; expired: boolean; ends_at: string | null; origin: string | null }
export interface CalEvent { key: string; household_id: string; notice_id: string; title: string; description: string; start: string; end: string; all_day: boolean; reminder_minutes: number | null; category: Category | null; actions?: { at: string; title: string; priority: string }[] }
export interface Reference { districts: string[]; needs: Record<string, string>; housing: string[]; work_patterns: string[]; commute_modes: string[] }
export interface Health { ok: boolean; llm_configured: boolean; google_enabled: boolean; model: string; fallback: string }

export interface Counted { count: number; label?: string; need?: string; district?: string }
export interface Dashboard {
  households: { total: number; google_connected: number; vulnerable: Counted[]; districts: Counted[] };
  notices: { current: number; past: number; running: number; rejected: number; failed: number; by_category: Record<string, number> };
  reach: { affected: number; urgent: number; by_level: Record<"high" | "medium" | "low", number>; vulnerable: Counted[]; districts: Counted[] };
  upcoming: { date: string; notices: { id: string; title: string; category: Category; origin: string | null; start: string; end: string; all_day: boolean; affected: number; urgent: number }[] }[];
  attention: { id: string; kind: "failed" | "ground" | "urgent"; title: string; detail: string }[];
  ai: { runs: number; avg_total_ms: number | null; avg_step_ms: Record<string, number | null>; ai_calls: number; fallback_calls: number;
        guard_corrections: number; ground_warnings: number; coverage_repaired: number; plans: number };
}

export interface SyncSource {
  id: string; name: string; agency: string; method: string; every_min: number; unit: string; endpoint: string;
  status: "ok" | "running" | "stale" | "error" | "never"; last_run: string | null; last_success: string | null; error: string | null;
  counts: { fetched: number; eligible: number; new: number; waiting: number } | null; next_run: string | null;
}
export interface SyncRun { source: string; trigger: string; started_at: string; ok: boolean; fetched: number; eligible: number; new: number; waiting: number; error: string | null; ms: number }
export interface SyncStatus { auto: boolean; enabled: boolean; now: string; sources: SyncSource[]; log: SyncRun[] }

export interface FeedItem {
  id: string; created_at: string; expired: boolean;
  notice: Omit<NoticeStructured, "geometries"> & { geometries: AreaGeometry[] };
  impact: Impact; plan: HouseholdPlan | null;
}

export interface LineUpcoming { id: string; kind: "first" | "morning"; kind_label: string; send_at: string; notice_id: string; title: string | null; category: Category | null }
export interface LineStatus {
  configured: boolean; add_friend_url: string | null; basic_id: string | null;
  group: { name: string; active: boolean; linked_at: string | null; left_at: string | null } | null;
  upcoming: LineUpcoming[];
}
export interface LinePairCode { code: string; command: string; expires_at: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

type Auth = { admin: true } | { household: string } | undefined;

function authHeaders(auth: Auth): Record<string, string> {
  if (!auth) return {};
  if ("admin" in auth) {
    const t = adminToken.get();
    return t ? { authorization: `Bearer ${t}` } : {};
  }
  const t = myHouseholds.token(auth.household);
  if (t) return { "x-household-token": t };
  const a = adminToken.get();
  return a ? { authorization: `Bearer ${a}` } : {};
}

async function request<T>(path: string, init?: RequestInit, auth?: Auth): Promise<T> {
  let res: Response;
  const base: Record<string, string> = init?.body instanceof FormData ? {} : { "content-type": "application/json" };
  const extra = (init?.headers ?? {}) as Record<string, string>;
  try {
    res = await fetch(`/api${path}`, { cache: "no-store", ...init, headers: { ...base, ...authHeaders(auth), ...extra } });
  } catch {
    throw new ApiError(0, "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจอินเทอร์เน็ตแล้วลองอีกครั้ง");
  }
  if (!res.ok) {
    let msg = "ระบบขัดข้องชั่วคราว ลองอีกครั้ง";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
      else if (Array.isArray(body.detail)) msg = "ข้อมูลไม่ครบหรือไม่ถูกต้อง ตรวจช่องที่กรอกอีกครั้ง";
    } catch { /* keep default */ }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const ADMIN = { admin: true } as const;
const own = (id: string) => ({ household: id });

export const api = {
  // public
  health: () => request<Health>("/health"),
  reference: () => request<Reference>("/reference"),
  createHousehold: (body: HouseholdInput) => request<Household>("/households", { method: "POST", body: JSON.stringify(body) }, ADMIN),
  understand: (notes: string) => request<{ needs: string[]; extra_notes: string[]; evidence: string[]; labels: Record<string, string>; provider: string }>("/households/understand", { method: "POST", body: JSON.stringify({ notes }) }),
  searchPlaces: (q: string, submit = false, signal?: AbortSignal) =>
    request<{ results: { name: string; lat: number; lng: number; type: string }[] }>(`/places/search?q=${encodeURIComponent(q)}${submit ? "&submit=1" : ""}`, { signal }),
  reverse: (lat: number, lng: number) => request<{ road: string | null; soi_number: number | null; district: string | null }>(`/places/reverse?lat=${lat}&lng=${lng}`),
  locate: (road: string, soi: number | null) => request<{ lat: number; lng: number; osm_name?: string }>("/households/locate", { method: "POST", body: JSON.stringify({ road, soi }) }),
  // own household (household token, or admin)
  household: (id: string, token?: string) => request<Household>(`/households/${id}`, token ? { headers: { "x-household-token": token } } : undefined, own(id)),
  updateHousehold: (id: string, body: HouseholdInput) => request<Household>(`/households/${id}`, { method: "PUT", body: JSON.stringify(body) }, own(id)),
  deleteHousehold: (id: string) => request<void>(`/households/${id}`, { method: "DELETE" }, own(id)),
  events: (id: string) => request<CalEvent[]>(`/households/${id}/events`, undefined, own(id)),
  feed: (id: string) => request<{ items: FeedItem[] }>(`/households/${id}/feed`, undefined, own(id)),
  feedItem: (id: string, nid: string) => request<FeedItem>(`/households/${id}/feed/${nid}`, undefined, own(id)),
  googleStart: (id: string) => request<{ url: string }>(`/households/${id}/google/start`, { method: "POST" }, own(id)),
  linePairCode: (id: string) => request<LinePairCode>(`/households/${id}/line/pair-code`, { method: "POST" }, own(id)),
  lineStatus: (id: string) => request<LineStatus>(`/households/${id}/line/status`, undefined, own(id)),
  googleSync: (id: string) => request<Record<string, number>>(`/households/${id}/google/sync`, { method: "POST" }, own(id)),
  // admin
  dashboard: () => request<Dashboard>("/admin/dashboard", undefined, ADMIN),
  notices: () => request<NoticeSummary[]>("/notices", undefined, ADMIN),
  notice: (id: string) => request<Notice>(`/notices/${id}`, undefined, ADMIN),
  deleteNotice: (id: string) => request<void>(`/notices/${id}`, { method: "DELETE" }, ADMIN),
  createNotice: (text: string, source_url?: string) => request<{ id: string; duplicate?: boolean }>("/notices", { method: "POST", body: JSON.stringify({ text, source_url }) }, ADMIN),
  fetchNotice: (url: string) => request<{ id: string }>("/notices/fetch", { method: "POST", body: JSON.stringify({ url }) }, ADMIN),
  lineSendNow: () => request<{ results: Record<string, number> }>("/admin/line/send-now", { method: "POST" }, ADMIN),
  syncStatus: () => request<SyncStatus>("/sync", undefined, ADMIN),
  syncAll: () => request<{ started: string[] }>("/sync", { method: "POST" }, ADMIN),
  syncOne: (id: string) => request<{ started: string[] }>(`/sync/${id}`, { method: "POST" }, ADMIN),
  setSyncAuto: (enabled: boolean) => request<{ auto: boolean }>("/sync/auto", { method: "PUT", body: JSON.stringify({ enabled }) }, ADMIN),
  uploadNotice: (file: File) => { const fd = new FormData(); fd.append("file", file); return request<{ id: string }>("/notices/upload", { method: "POST", body: fd }, ADMIN); },
};

export function icsUrl(h: { ics_token: string }, id: string, download = false) {
  return `/api/households/${id}/calendar.ics?token=${encodeURIComponent(h.ics_token)}${download ? "&download=1" : ""}`;
}
