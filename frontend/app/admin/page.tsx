"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, BellRing, CheckCircle2, ChevronRight, HeartPulse, MapPinOff, RefreshCw, ScrollText, Send, ShieldCheck, type LucideIcon } from "lucide-react";
import { api, type Dashboard, type NoticeSummary, type SyncStatus } from "@/lib/api";
import { CATEGORY_TH, TH_DAYS, TH_DAYS_SHORT, TH_MONTHS, bkk, dayColor, hhmm, shortDate } from "@/lib/thai";
import { CategoryBadge, Notice as Callout, SectionTitle } from "@/components/ui";

const STATUS_TH: Record<string, string> = { queued: "รอคิว", running: "กำลังอ่าน", done: "เสร็จ", rejected: "ไม่รับ", failed: "อ่านไม่สำเร็จ" };
const STEPS: { key: string; label: string; color: string }[] = [
  { key: "classify", label: "แยกประเภท", color: "var(--ai)" },
  { key: "extract", label: "ดึงวันเวลาและพื้นที่", color: "color-mix(in oklab, var(--ai) 62%, white)" },
  { key: "ground", label: "แปลงเป็นแผนที่", color: "var(--tool)" },
  { key: "advise", label: "เขียนแผนเฉพาะบ้าน", color: "color-mix(in oklab, var(--tool) 55%, white)" },
];
const ATTN: Record<string, { icon: LucideIcon; tone: string }> = {
  feed: { icon: RefreshCw, tone: "text-red" },
  failed: { icon: AlertTriangle, tone: "text-red" },
  urgent: { icon: HeartPulse, tone: "text-red" },
  ground: { icon: MapPinOff, tone: "text-tool" },
};

const secs = (ms: number | null | undefined) => (ms == null ? "–" : (ms / 1000).toFixed(ms < 10000 ? 1 : 0));
const noon = (date: string) => `${date}T12:00:00+07:00`;

function AttentionList({ items }: { items: { key: string; kind: string; title: string; detail: string; href: string }[] }) {
  if (items.length === 0) {
    return (
      <p className="flex items-center gap-2 rounded-[var(--radius-sheet)] bg-ai-wash px-4 py-3 text-[0.92rem] font-medium text-ai">
        <CheckCircle2 aria-hidden size={18} className="shrink-0" /> ไม่มีเรื่องที่ต้องแก้ ระบบทำงานปกติ
      </p>
    );
  }
  return (
    <ul className="divide-y divide-rule overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
      {items.map((a) => {
        const { icon: Icon, tone } = ATTN[a.kind];
        return (
          <li key={a.key} className="min-w-0">
            <Link href={a.href} className="flex items-start gap-3 px-4 py-3 hover:bg-paper-2">
              <Icon aria-hidden size={18} className={`mt-0.5 shrink-0 ${tone}`} />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-semibold">{a.title}</span>
                <span className="block text-[0.84rem] leading-snug text-ink-2">{a.detail}</span>
              </span>
              <ChevronRight aria-hidden size={18} className="mt-0.5 shrink-0 text-ink-3" />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function Week({ days }: { days: Dashboard["upcoming"] }) {
  const firstBusy = days.findIndex((d) => d.notices.some((n) => n.affected > 0));
  const [picked, setPicked] = useState(firstBusy >= 0 ? firstBusy : 0);
  const day = days[picked];
  const p = bkk(noon(day.date));

  return (
    <div>
      <ol className="grid grid-cols-7 gap-1.5" role="tablist" aria-label="เลือกวัน">
        {days.map((d, i) => {
          const q = bkk(noon(d.date));
          const hit = d.notices.reduce((s, n) => s + n.affected, 0);
          const on = i === picked;
          return (
            <li key={d.date} className="min-w-0">
              <button type="button" role="tab" aria-selected={on} onClick={() => setPicked(i)}
                aria-label={`${TH_DAYS[q.weekday]} ${q.day} ${TH_MONTHS[q.month]} · ${hit ? `${hit} บ้านต้องเตรียมตัว` : `${d.notices.length} ประกาศ`}`}
                className={`flex w-full flex-col items-center overflow-hidden rounded-xl border bg-sheet pb-2 transition-[transform,box-shadow,border-color] duration-200 ${on ? "-translate-y-1 border-ink shadow-[0_6px_14px_-6px_rgb(23_20_15/0.35)]" : "border-rule hover:border-rule-strong"}`}>
                <span className="block h-1.5 w-full" style={{ background: dayColor(q.weekday) }} />
                <span className="mt-1 text-[0.68rem] font-semibold text-ink-2">{i === 0 ? "วันนี้" : TH_DAYS_SHORT[q.weekday]}</span>
                <span className={`num text-[1.55rem] font-extrabold leading-none ${q.weekday === 0 ? "text-red" : "text-ink"}`}>{q.day}</span>
                <span className={`num mt-1 min-w-6 rounded-full px-1.5 text-center text-[0.74rem] font-bold leading-[1.15rem] ${hit ? "bg-red text-white" : d.notices.length ? "bg-paper-2 text-ink-2" : "text-rule-strong"}`}>
                  {hit || (d.notices.length ? d.notices.length : "–")}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-[0.75rem] text-ink-3">
        <span className="mr-1 inline-block size-2 rounded-full bg-red align-middle" /> จำนวนบ้านที่ต้องเตรียมตัว
        <span className="ml-3 mr-1 inline-block size-2 rounded-full bg-rule-strong align-middle" /> มีประกาศแต่ไม่มีบ้านโดน
      </p>

      <div className="mt-4 rounded-[var(--radius-sheet)] border border-rule bg-sheet">
        <p className="border-b border-dashed border-rule-strong px-4 py-2.5 text-[0.92rem] font-semibold">
          วัน{TH_DAYS[p.weekday]}ที่ <span className="num text-[1.1rem]">{p.day}</span> {TH_MONTHS[p.month]}
          <span className="ml-1.5 font-normal text-ink-3">· {day.notices.length ? `${day.notices.length} ประกาศ` : "ไม่มีประกาศ"}</span>
        </p>
        {day.notices.length === 0 ? (
          <p className="px-4 py-4 text-[0.88rem] text-ink-3">ปฏิทินทุกบ้านเงียบในวันนี้</p>
        ) : (
          <ul className="divide-y divide-rule">
            {day.notices.map((n) => (
              <li key={n.id} className="min-w-0">
                <Link href={`/admin/notices/${n.id}`} className="grid grid-cols-[4.4rem_1fr_auto] items-start gap-3 px-4 py-3 hover:bg-paper-2">
                  <span className="num pt-0.5 text-[1.05rem] font-bold leading-tight">
                    {n.all_day ? "ทั้งวัน" : <>{hhmm(n.start)}<span className="block text-[0.8rem] font-semibold text-ink-3">ถึง {hhmm(n.end)}</span></>}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">{n.title}</span>
                    <span className="mt-1 flex flex-wrap items-center gap-1.5"><CategoryBadge category={n.category} />
                      {n.origin && <span className="text-[0.75rem] text-ink-3">ซิงค์อัตโนมัติ</span>}</span>
                  </span>
                  <span className="text-right">
                    <span className={`num block text-[1.45rem] font-bold leading-none ${n.affected ? "text-red" : "text-ink-3"}`}>{n.affected}</span>
                    <span className="text-[0.72rem] text-ink-3">บ้าน</span>
                    {n.urgent > 0 && <span className="mt-0.5 flex items-center justify-end gap-0.5 text-[0.7rem] font-bold text-red"><BellRing aria-hidden size={11} />ด่วน {n.urgent}</span>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function Vulnerable({ d }: { d: Dashboard }) {
  const hit = Object.fromEntries(d.reach.vulnerable.map((v) => [v.need, v.count]));
  if (d.households.vulnerable.length === 0) return <Callout>ยังไม่มีบ้านที่ระบุกลุ่มเปราะบาง</Callout>;
  return (
    <ul className="grid gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3.5">
      {[...d.households.vulnerable].sort((x, y) => (hit[y.need!] ?? 0) - (hit[x.need!] ?? 0)).map((v) => {
        const a = hit[v.need!] ?? 0;
        return (
          <li key={v.need} className="grid grid-cols-[1fr_auto] items-baseline gap-x-3">
            <span className="text-[0.9rem] font-semibold">{v.label}</span>
            <span className="text-[0.82rem] text-ink-3"><span className={`num text-[1.1rem] font-bold ${a ? "text-red" : "text-ink"}`}>{a}</span> / <span className="num">{v.count}</span></span>
            <span className="col-span-2 mt-1 h-1.5 overflow-hidden rounded-full bg-paper-2">
              <span className="block h-full rounded-full bg-red" style={{ width: `${(a / v.count) * 100}%` }} />
            </span>
          </li>
        );
      })}
      {d.reach.districts.length > 0 && (
        <li className="border-t border-rule pt-2.5 text-[0.82rem] text-ink-2">
          เขตที่โดนมากสุด {d.reach.districts.map((x) => <span key={x.district} className="mr-2 whitespace-nowrap"><b className="font-semibold">{x.district}</b> <span className="num">{x.count}</span></span>)}
        </li>
      )}
    </ul>
  );
}

function AiWork({ ai, notices }: { ai: Dashboard["ai"]; notices: Dashboard["notices"] }) {
  const parts = STEPS.map((s) => ({ ...s, ms: ai.avg_step_ms[s.key] ?? 0 }));
  const sum = parts.reduce((t, s) => t + s.ms, 0) || 1;
  const facts: [string, string, boolean][] = [
    ["โค้ดแก้วันที่หรือพื้นที่ที่ AI อ่านผิด", `${ai.guard_corrections} จุด`, false],
    ["แผนที่ AI ลืมเรื่องสำคัญ แล้วโค้ดสั่งเขียนใหม่", `${ai.coverage_repaired} / ${ai.plans} แผน`, false],
    ["แปลงพื้นที่เป็นแผนที่ได้ไม่ครบ", `${ai.ground_warnings} ประกาศ`, ai.ground_warnings > 0],
    ["ต้องใช้ AI ตัวสำรอง", `${ai.fallback_calls} / ${ai.ai_calls} ครั้ง`, ai.fallback_calls > 0],
    ["ไม่ใช่ประกาศ / นอกกรุงเทพฯ / หมดอายุ", `${notices.rejected} ข้อความ`, false],
    ["อ่านไม่สำเร็จ", `${notices.failed} ประกาศ`, notices.failed > 0],
  ];
  if (ai.runs === 0) return <Callout>ยังไม่มีประกาศที่อ่านเสร็จ</Callout>;
  return (
    <div className="rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3.5">
      <p className="text-[0.88rem] text-ink-2">
        เฉลี่ยประกาศละ <span className="num text-[1.6rem] font-bold leading-none text-ink">{secs(ai.avg_total_ms)}</span> วินาที
        <span className="text-ink-3"> · จาก <span className="num">{ai.runs}</span> ประกาศล่าสุด</span>
      </p>
      <div className="mt-3 flex h-3 overflow-hidden rounded-full" role="img"
        aria-label={parts.map((s) => `${s.label} ${secs(s.ms)} วินาที`).join(", ")}>
        {parts.map((s) => <span key={s.key} style={{ width: `${(s.ms / sum) * 100}%`, background: s.color }} />)}
      </div>
      <ul className="mt-2.5 grid grid-cols-2 gap-x-4 gap-y-1 text-[0.8rem]">
        {parts.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: s.color }} />
            <span className="min-w-0 flex-1 truncate text-ink-2">{s.label}</span>
            <span className="num font-semibold">{secs(s.ms)}s</span>
          </li>
        ))}
      </ul>
      <dl className="mt-3.5 grid gap-1.5 border-t border-rule pt-3 text-[0.84rem]">
        {facts.map(([k, v, warn]) => (
          <div key={k} className="flex justify-between gap-3">
            <dt className="text-ink-2">{k}</dt>
            <dd className={`num shrink-0 font-semibold ${warn ? "text-red" : ""}`}>{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function NoticeRows({ items }: { items: NoticeSummary[] }) {
  return (
    <ul className="divide-y divide-rule overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
      {items.map((n) => (
        <li key={n.id} className="min-w-0">
          <Link href={`/admin/notices/${n.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-paper-2">
            <div className="min-w-0 flex-1">
              <p className="text-[0.76rem] text-ink-3">{n.category ? CATEGORY_TH[n.category] : "ประกาศ"} · {shortDate(n.created_at)} · {STATUS_TH[n.status]}{n.origin ? " · ซิงค์อัตโนมัติ" : ""}</p>
              <p className="mt-0.5 truncate font-semibold">{n.title}</p>
            </div>
            {n.status === "done" && <span className="text-right text-[0.76rem] text-ink-3"><span className="num block text-[1.3rem] font-bold leading-none text-ink">{n.affected}</span>บ้าน</span>}
          </Link>
        </li>
      ))}
    </ul>
  );
}

const LINE_RESULT_TH: Record<string, string> = {
  sent: "ส่งแล้ว", no_group: "ยังไม่เชื่อมกลุ่ม", expired: "หมดเวลาแล้ว", cancelled: "ยกเลิก", retry: "ส่งไม่ผ่าน จะลองใหม่", failed: "ส่งไม่สำเร็จ",
};

function LineSendNow() {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "error" | "info"; text: string } | null>(null);
  async function send() {
    setBusy(true);
    setMsg(null);
    try {
      const { results } = await api.lineSendNow();
      const parts = Object.entries(results).map(([k, n]) => `${LINE_RESULT_TH[k] ?? k} ${n}`);
      setMsg(parts.length
        ? { tone: results.sent ? "ok" : "info", text: parts.join(" · ") }
        : { tone: "info", text: "ไม่มีข้อความ LINE ที่รอส่ง" });
    } catch (e) {
      setMsg({ tone: "error", text: e instanceof Error ? e.message : "ส่งไม่สำเร็จ" });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mt-2">
      <button type="button" onClick={send} disabled={busy}
        className="flex min-h-12 w-full items-center justify-center gap-2 rounded-[var(--radius-control)] border border-rule-strong bg-sheet px-4 font-semibold hover:border-ink-3 disabled:opacity-60">
        <Send aria-hidden size={18} /> {busy ? "กำลังส่ง…" : "ส่งแจ้งเตือน LINE ตอนนี้ (สำหรับเดโม)"}
      </button>
      <p className="mt-1 text-[0.78rem] text-ink-3">ส่งข้อความถัดไปของทุกบ้านทันที ไม่ต้องรอเวลาที่ตั้งไว้</p>
      {msg && <div className="mt-2"><Callout tone={msg.tone}>{msg.text}</Callout></div>}
    </div>
  );
}

export default function AdminHome() {
  const [notices, setNotices] = useState<NoticeSummary[] | null>(null);
  const [dash, setDash] = useState<Dashboard | null>(null);
  const [sync, setSync] = useState<SyncStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.notices().then(setNotices).catch((e) => setError(e.message));
    api.dashboard().then(setDash).catch((e) => setError(e.message));
    api.syncStatus().then(setSync).catch(() => {});
  }, []);

  const attention = useMemo(() => {
    const feed = (sync?.sources ?? []).filter((s) => s.status === "error").map((s) => ({
      key: `feed-${s.id}`, kind: "feed", title: `ซิงค์${s.name}ไม่สำเร็จ`, detail: s.error ?? "ดูรายละเอียดที่หน้าแหล่งข้อมูล", href: "/admin/sources",
    }));
    const rest = (dash?.attention ?? []).map((a, i) => ({ key: `${a.kind}-${a.id}-${i}`, ...a, href: `/admin/notices/${a.id}` }));
    const order = ["feed", "failed", "urgent", "ground"];
    return [...feed, ...rest].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)).slice(0, 8);
  }, [dash, sync]);

  const today = bkk(new Date());
  const fresh = sync ? sync.sources.filter((s) => s.status === "ok" || s.status === "running").length : null;
  const current = notices?.filter((n) => !n.expired) ?? [];
  const past = notices?.filter((n) => n.expired) ?? [];

  return (
    <div>
      <p suppressHydrationWarning className="text-[0.85rem] font-semibold text-ink-2">วัน{TH_DAYS[today.weekday]}ที่ {today.day} {TH_MONTHS[today.month]}</p>
      <h1 className="mt-0.5 text-[1.55rem] font-bold leading-tight tracking-[-0.02em] text-balance">
        {!dash ? "กำลังโหลดภาพรวม…" : dash.reach.affected > 0
          ? <><span className="num text-[2rem] text-red">{dash.reach.affected}</span> บ้านต้องเตรียมตัว{dash.reach.urgent > 0 && <> · ด่วน <span className="num text-[2rem] text-red">{dash.reach.urgent}</span></>}</>
          : "ยังไม่มีบ้านไหนต้องเตรียมตัว"}
      </h1>
      {dash && (
        <p className="mt-1 text-[0.86rem] text-ink-2">
          ประกาศที่ยังมีผล <b className="num">{dash.notices.current}</b> · บ้านที่ลงทะเบียน <b className="num">{dash.households.total}</b> · ต่อ Google Calendar <b className="num">{dash.households.google_connected}</b>
          {dash.notices.running > 0 && <> · AI กำลังอ่าน <b className="num">{dash.notices.running}</b></>}
        </p>
      )}

      <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
        <Link href="/admin/notices/new" className="flex min-h-12 items-center justify-center gap-2 rounded-[var(--radius-control)] bg-red px-4 font-semibold text-white shadow-[0_1px_0_rgb(0_0_0/0.15)] hover:bg-red-deep">
          <ScrollText aria-hidden size={18} /> วางประกาศ
        </Link>
        <Link href="/admin/sources" className="flex min-h-12 items-center gap-2 rounded-[var(--radius-control)] border border-rule-strong bg-sheet px-3.5 hover:border-ink-3">
          <span aria-hidden className={`size-2.5 rounded-full ${fresh == null ? "bg-rule-strong" : fresh === sync!.sources.length ? "bg-ai" : "bg-red"}`} />
          <span className="text-[0.9rem] font-semibold">แหล่งข้อมูล</span>
          {sync && <span className="num text-[0.85rem] text-ink-3">{fresh}/{sync.sources.length}</span>}
        </Link>
      </div>
      <LineSendNow />
      {error && <div className="mt-3"><Callout tone="error">{error}</Callout></div>}

      {dash && (
        <>
          <SectionTitle aside={attention.length ? <span className="num text-[0.85rem] font-semibold text-red">{attention.length} เรื่อง</span> : undefined}>ต้องดู</SectionTitle>
          <AttentionList items={attention} />

          <SectionTitle>7 วันข้างหน้า</SectionTitle>
          <Week days={dash.upcoming} />

          <SectionTitle aside={<span className="text-[0.82rem] text-ink-3">โดน / ลงทะเบียน</span>}>กลุ่มเปราะบาง</SectionTitle>
          <Vulnerable d={dash} />

          <SectionTitle>AI ทำงานอย่างไร</SectionTitle>
          <AiWork ai={dash.ai} notices={dash.notices} />
        </>
      )}

      <SectionTitle aside={<span className="num text-[0.85rem] text-ink-3">{current.length}</span>}>ประกาศที่ยังมีผล</SectionTitle>
      {notices && (current.length ? <NoticeRows items={current} /> : <Callout>ไม่มีประกาศที่ยังมีผล</Callout>)}
      {past.length > 0 && (
        <details className="group mt-4">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1.5 text-[0.92rem] font-semibold text-ink-2 hover:text-ink">
            <ChevronRight aria-hidden size={16} className="transition-transform group-open:rotate-90" /> ผ่านไปแล้ว <span className="num font-normal text-ink-3">{past.length}</span>
          </summary>
          <p className="mb-3 text-[0.82rem] text-ink-3">ไม่ส่งนัดใหม่และไม่แก้นัดเดิมในปฏิทินผู้ใช้</p>
          <NoticeRows items={past} />
        </details>
      )}

      <p className="mt-8 flex items-start gap-1.5 text-[0.8rem] text-ink-3">
        <ShieldCheck aria-hidden size={15} className="mt-0.5 shrink-0" />
        หน้านี้แสดงเฉพาะตัวเลขรวม ไม่มีรายชื่อ ที่อยู่ หรือลิงก์ปฏิทินของบ้านผู้ใช้
      </p>
    </div>
  );
}
