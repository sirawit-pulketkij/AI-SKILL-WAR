"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Check, Construction, Copy, Droplets, RefreshCw, Wind, Zap, type LucideIcon } from "lucide-react";
import { api, type NoticeSummary, type SyncSource, type SyncStatus } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { Button, Notice as Callout, SectionTitle } from "@/components/ui";

const ICON: Record<string, LucideIcon> = { air4thai: Wind, mwa: Droplets, mea: Zap, longdo: Construction };
const SHORT: Record<string, string> = { air4thai: "ฝุ่น", mwa: "ประปา", mea: "ไฟฟ้า", longdo: "ถนน" };
const PILL: Record<SyncSource["status"], { label: string; cls: string }> = {
  ok: { label: "ปกติ", cls: "bg-ai-wash text-ai" },
  running: { label: "กำลังซิงค์", cls: "bg-gold-wash text-tool" },
  stale: { label: "ข้อมูลเก่า", cls: "bg-gold-wash text-tool" },
  error: { label: "ผิดพลาด", cls: "bg-red-wash text-red" },
  never: { label: "ยังไม่เคยซิงค์", cls: "bg-paper-2 text-ink-3" },
};
const STATUS_TH: Record<string, string> = { queued: "รอ AI", running: "AI กำลังอ่าน", done: "เสร็จ", rejected: "ไม่รับ", failed: "อ่านไม่สำเร็จ" };

const pad = (n: number) => String(n).padStart(2, "0");
const cadence = (m: number) => (m % 60 === 0 ? `ทุก ${m / 60} ชั่วโมง` : `ทุก ${m} นาที`);
function ago(ms: number) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 10) return "เมื่อสักครู่";
  if (s < 60) return `${s} วินาทีที่แล้ว`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} นาทีที่แล้ว` : `${Math.floor(m / 60)} ชั่วโมงที่แล้ว`;
}
const clock = (iso: string) => { const d = new Date(iso); return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`; };

function SourceCard({ s, now, auto, onSync }: { s: SyncSource; now: number; auto: boolean; onSync: () => void }) {
  const Icon = ICON[s.id] ?? RefreshCw;
  const [copied, setCopied] = useState(false);
  const last = s.last_run ? new Date(s.last_run).getTime() : null;
  const every = s.every_min * 60_000;
  const left = s.next_run ? new Date(s.next_run).getTime() - now : null;
  const frac = last ? Math.min(1, (now - last) / every) : 0;
  const running = s.status === "running";
  const c = s.counts;

  return (
    <article className="min-w-0 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4">
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-paper-2"><Icon aria-hidden size={20} className="text-ink-2" /></span>
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold leading-tight">{s.name}</h3>
          <p className="text-[0.8rem] text-ink-3">{s.agency}</p>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-[0.72rem] font-bold ${PILL[s.status].cls}`}>{PILL[s.status].label}</span>
      </div>
      <p className="mt-2.5 flex flex-wrap gap-1.5 text-[0.72rem] text-ink-2">
        <span className="rounded bg-paper-2 px-1.5 py-0.5">{s.method}</span>
        <span className="rounded bg-paper-2 px-1.5 py-0.5">{cadence(s.every_min)}</span>
      </p>

      <div className="mt-3 flex items-end gap-2">
        <span className="num text-[2rem] font-bold leading-none">{c ? c.fetched.toLocaleString("th-TH") : "–"}</span>
        <span className="pb-0.5 text-[0.82rem] text-ink-3">{s.unit}</span>
        <span className="ml-auto text-right text-[0.75rem] leading-tight text-ink-3">
          {s.last_run ? <><b className="num font-semibold text-ink-2">ซิงค์ล่าสุด {clock(s.last_run)}</b><br />{ago(now - last!)}</> : "ยังไม่เคยซิงค์"}
        </span>
      </div>
      {c && s.id !== "air4thai" && (
        <p className="mt-2 text-[0.8rem] text-ink-2">
          ในกรุงเทพฯ และยังไม่จบ <b className="num">{c.eligible}</b> · ส่งให้ AI รอบนี้ <b className="num">{c.new}</b>
          {c.waiting > 0 && <> · รอรอบหน้า <b className="num">{c.waiting}</b></>}
        </p>
      )}
      {s.error && <p className="mt-2 rounded-md bg-red-wash px-2.5 py-1.5 text-[0.8rem] text-red">{s.error}</p>}

      <div className="mt-3">
        <div className="flex justify-between text-[0.75rem] text-ink-3">
          <span>{running ? "กำลังดึงข้อมูล" : !auto ? "ซิงค์อัตโนมัติปิดอยู่" : `รอบถัดไป ${cadence(s.every_min)}`}</span>
          <span className="num">{!running && auto && left != null ? (left <= 0 ? "ถึงรอบแล้ว" : `อีก ${Math.floor(left / 60000)}:${pad(Math.floor((left % 60000) / 1000))}`) : ""}</span>
        </div>
        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-paper-2">
          <div className={`h-full rounded-full ${running ? "animate-pulse bg-gold" : "bg-ai"}`} style={{ width: `${running ? 100 : frac * 100}%` }} />
        </div>
      </div>

      <div className="mt-3 flex items-center gap-1.5 rounded-md bg-paper-2 py-1 pl-2.5 pr-1">
        <code className="min-w-0 flex-1 truncate text-[0.72rem] text-ink-2" title={s.endpoint}>{s.endpoint.replace(/^https?:\/\//, "")}</code>
        <button type="button" aria-label={`คัดลอก endpoint ของ ${s.name}`} className="grid size-9 shrink-0 place-items-center rounded-md hover:bg-sheet"
          onClick={() => { navigator.clipboard?.writeText(s.endpoint).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1400); }).catch(() => {}); }}>
          {copied ? <Check aria-hidden size={15} className="text-ai" /> : <Copy aria-hidden size={15} className="text-ink-3" />}
        </button>
      </div>
      <Button variant="secondary" className="mt-3 min-h-11 w-full text-[0.92rem]" onClick={onSync} disabled={running}>
        <RefreshCw aria-hidden size={16} className={running ? "animate-spin" : ""} /> {running ? "กำลังซิงค์…" : "ซิงค์แหล่งนี้"}
      </Button>
    </article>
  );
}

export default function SourcesPage() {
  const [data, setData] = useState<SyncStatus | null>(null);
  const [notices, setNotices] = useState<NoticeSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [filter, setFilter] = useState("all");
  const [kick, setKick] = useState(0);

  const load = useCallback(async () => {
    try {
      const [s, n] = await Promise.all([api.syncStatus(), api.notices()]);
      setData(s); setNotices(n.filter((x) => x.origin)); setError(null);
    } catch (e) { setError(e instanceof Error ? e.message : "โหลดไม่สำเร็จ"); }
  }, []);

  useEffect(() => { queueMicrotask(load); }, [load, kick]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const busy = data?.sources.some((s) => s.status === "running") || notices.some((n) => n.status === "queued" || n.status === "running");
  useEffect(() => { const t = setInterval(load, busy ? 3000 : 15000); return () => clearInterval(t); }, [load, busy]);

  async function act(fn: () => Promise<unknown>) {
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : "สั่งไม่สำเร็จ"); }
    setTimeout(() => setKick((k) => k + 1), 400);
  }

  if (!data) return error ? <Callout tone="error">{error}</Callout> : <p className="text-ink-3">กำลังโหลดแหล่งข้อมูล…</p>;

  const fresh = data.sources.filter((s) => s.status === "ok" || s.status === "running").length;
  const latest = data.sources.map((s) => s.last_success).filter(Boolean).sort().at(-1);
  const running = data.sources.filter((s) => s.status === "running").length;
  const shown = filter === "all" ? notices : notices.filter((n) => n.origin === filter);
  const names = Object.fromEntries(data.sources.map((s) => [s.id, s.name]));

  return (
    <div>
      <h1 className="text-[1.6rem] font-bold leading-tight tracking-tight">แหล่งข้อมูลและการซิงค์</h1>
      <p className="mt-1 text-[0.88rem] text-ink-2" aria-live="polite">
        <b className="num">{fresh} จาก {data.sources.length}</b> แหล่งทันสมัย
        {latest && <> · อัปเดตล่าสุด <b className="num">{clock(latest)}</b> น.</>}
        {running > 0 && <> · กำลังซิงค์ {running} แหล่ง</>}
      </p>
      {!data.enabled && <div className="mt-3"><Callout>เซิร์ฟเวอร์ปิดการซิงค์อัตโนมัติไว้ (SYNC_ENABLED=false) กดซิงค์เองได้</Callout></div>}

      <div className="mt-4 grid grid-cols-[1fr_auto] items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-3">
        <button type="button" role="switch" aria-checked={data.auto} onClick={() => act(() => api.setSyncAuto(!data.auto))} className="flex min-h-11 items-center gap-3 text-left">
          <span className={`relative h-7 w-12 shrink-0 rounded-full transition-colors ${data.auto ? "bg-ai" : "bg-rule-strong"}`}>
            <span className={`absolute top-1 size-5 rounded-full bg-white shadow transition-[left] ${data.auto ? "left-6" : "left-1"}`} />
          </span>
          <span className="leading-tight"><span className="block font-semibold">ซิงค์อัตโนมัติ</span><span className="text-[0.78rem] text-ink-3">ตามรอบของแต่ละแหล่ง</span></span>
        </button>
        <Button onClick={() => act(() => api.syncAll())} disabled={running > 0} className="min-h-11 px-4 text-[0.92rem]">
          <RefreshCw aria-hidden size={16} className={running ? "animate-spin" : ""} /> {running ? `กำลังซิงค์ ${data.sources.length - running}/${data.sources.length}` : "ซิงค์ทั้งหมด"}
        </Button>
      </div>
      {error && <div className="mt-3"><Callout tone="error">{error}</Callout></div>}

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {data.sources.map((s) => <SourceCard key={s.id} s={s} now={now} auto={data.auto && data.enabled} onSync={() => act(() => api.syncOne(s.id))} />)}
      </div>
      <p className="mt-3 text-[0.78rem] leading-relaxed text-ink-3">
        โค้ดกรองก่อนเรียก AI: เอาเฉพาะรายการในกรุงเทพฯ ที่ยังไม่จบ (Longdo เอาเฉพาะปิดถนน/งานบนถนนหรือเหตุที่ยาวเกิน 3 ชั่วโมง)
        รายการที่เคยอ่านแล้วไม่ส่งซ้ำ และส่งให้ AI ไม่เกินรอบละ 5 รายการต่อแหล่ง ที่เหลือรอรอบถัดไป
      </p>

      <SectionTitle aside={<span className="text-[0.85rem] text-ink-3">{shown.length} รายการ</span>}>ประกาศที่ได้จากการซิงค์</SectionTitle>
      <div className="-mt-1 mb-3 flex flex-wrap gap-1.5" role="group" aria-label="กรองตามแหล่งข้อมูล">
        {[["all", "ทั้งหมด", notices.length], ...data.sources.map((s) => [s.id, SHORT[s.id] ?? s.name, notices.filter((n) => n.origin === s.id).length])].map(([id, label, n]) => (
          <button key={id as string} type="button" aria-pressed={filter === id} onClick={() => setFilter(id as string)}
            className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-[0.82rem] font-semibold ${filter === id ? "border-ink bg-ink text-white" : "border-rule-strong bg-sheet text-ink-2 hover:border-ink-3"}`}>
            {label as string} <span className="num opacity-70">{n as number}</span>
          </button>
        ))}
      </div>
      {shown.length === 0 ? <Callout>ยังไม่มีประกาศจากแหล่งนี้</Callout> : (
        <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet">
          {shown.slice(0, 30).map((n) => (
            <li key={n.id} className="min-w-0">
              <Link href={`/admin/notices/${n.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-paper-2">
                <div className="min-w-0 flex-1">
                  <p className="text-[0.75rem] text-ink-3">{names[n.origin!] ?? n.origin} · {shortDate(n.created_at)} {hhmm(n.created_at)} · {STATUS_TH[n.status]}{n.expired ? " · ผ่านไปแล้ว" : ""}</p>
                  <p className="mt-0.5 truncate font-semibold">{n.title}</p>
                </div>
                {n.status === "done" && <span className="text-right text-[0.78rem] text-ink-3"><span className="num block text-[1.3rem] font-bold leading-none text-ink">{n.affected}</span>บ้านโดน</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}

      <SectionTitle>บันทึกการซิงค์</SectionTitle>
      {data.log.length === 0 ? <Callout>ยังไม่มีการซิงค์</Callout> : (
        <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet text-[0.82rem]">
          {data.log.slice(0, 20).map((r, i) => (
            <li key={i} className="grid grid-cols-[4.2rem_1fr] gap-2 px-4 py-2.5">
              <span className="num text-ink-3">{clock(r.started_at)}</span>
              <span className="min-w-0">
                <span className="font-semibold">{names[r.source] ?? r.source}</span>
                <span className="text-ink-3"> · {r.trigger === "auto" ? "อัตโนมัติ" : r.trigger} · <span className="num">{(r.ms / 1000).toFixed(1)}s</span></span>
                <span className={`block ${r.ok ? "text-ink-2" : "text-red"}`}>
                  {r.ok ? (r.source === "air4thai" ? `อ่าน ${r.fetched} สถานี` : `ดึง ${r.fetched} · ผ่านตัวกรอง ${r.eligible} · ส่งให้ AI ${r.new}${r.waiting ? ` · รอ ${r.waiting}` : ""}`) : r.error}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
