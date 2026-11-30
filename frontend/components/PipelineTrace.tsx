"use client";

import { AlertTriangle, Check, ChevronDown, X } from "lucide-react";
import type { TraceStep } from "@/lib/api";
import { hhmm } from "@/lib/thai";

const PLANNED: { key: string; title: string; actor: TraceStep["actor"] }[] = [
  { key: "clean", title: "ทำความสะอาดข้อความ", actor: "code" },
  { key: "classify", title: "แยกประเภทประกาศ", actor: "ai" },
  { key: "extract", title: "ดึงวันเวลาและพื้นที่", actor: "ai" },
  { key: "guard", title: "ตรวจกับต้นฉบับ", actor: "code" },
  { key: "ground", title: "แปลงพื้นที่เป็นแผนที่", actor: "ai" },
  { key: "match", title: "จับคู่กับบ้านทุกหลัง", actor: "code" },
  { key: "advise", title: "เขียนแผนเฉพาะบ้าน", actor: "ai" },
  { key: "calendar", title: "วางลงปฏิทิน", actor: "code" },
];

const ACTOR = {
  ai: { label: "AI", cls: "bg-ai-wash text-ai" },
  code: { label: "โค้ด", cls: "bg-paper-2 text-ink-2" },
  tool: { label: "เครื่องมือ", cls: "bg-tool-wash text-tool" },
};

interface ToolCall { tool: string; args?: Record<string, unknown>; result?: Record<string, unknown> }

function ToolCalls({ calls }: { calls: ToolCall[] }) {
  return (
    <ol className="grid gap-1.5">
      {calls.map((c, i) => {
        const rejected = Array.isArray(c.result?.rejected);
        const ok = c.result?.ok === true || c.result?.found === true;
        return (
          <li key={i} className="grid grid-cols-[1.5rem_1fr] gap-2 text-[0.85rem]">
            <span className="num pt-0.5 text-right text-ink-3">{i + 1}</span>
            <div className={`rounded-md px-2.5 py-1.5 ${rejected ? "bg-red-wash" : ok ? "bg-ai-wash/60" : "bg-paper-2"}`}>
              <p className="font-mono text-[0.78rem] font-semibold text-ink">
                {c.tool}
                <span className="font-normal text-ink-3">({Object.entries(c.args ?? {}).filter(([k]) => k !== "area_index").map(([, v]) => (typeof v === "object" ? "…" : String(v))).join(", ")})</span>
              </p>
              {rejected ? (
                <p className="text-red-deep">ถูกปฏิเสธ: {(c.result!.rejected as string[]).join(" · ")} — AI ลองใหม่</p>
              ) : c.result?.length_m ? (
                <p className="text-ai">ผ่านการตรวจ · ยาว <span className="num">{String(c.result.length_m)}</span> ม.</p>
              ) : c.result?.found === true ? (
                <p className="text-ink-2">พบ {String(c.result.osm_name ?? "")} {c.result.lat ? <span className="num text-ink-3">({String(c.result.lat)}, {String(c.result.lng)})</span> : null}</p>
              ) : c.result?.found === false ? (
                <p className="text-ink-3">ไม่พบ {String(c.result.hint ?? "")}</p>
              ) : Array.isArray(c.result?.candidates) ? (
                <p className="text-ink-2">{(c.result!.candidates as unknown[]).length} ตัวเลือก</p>
              ) : c.result?.error ? (
                <p className="text-red-deep">{String(c.result.error)}</p>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function StepData({ step }: { step: TraceStep }) {
  const data = step.data as Record<string, unknown> | unknown[] | null;
  if (!data) return null;
  if (step.key === "ground" && data && !Array.isArray(data) && Array.isArray(data.tool_calls)) {
    return <ToolCalls calls={data.tool_calls as ToolCall[]} />;
  }
  if (step.key === "guard" && data && !Array.isArray(data)) {
    const notes = (data.corrections as string[]) ?? [];
    return notes.length ? (
      <ul className="list-disc space-y-1 pl-5 text-[0.88rem] text-ink-2">{notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
    ) : <p className="text-[0.88rem] text-ai">วันที่ เวลา และพื้นที่ทุกช่องพบในประกาศต้นฉบับตรงตัว</p>;
  }
  return (
    <pre className="max-h-72 overflow-auto rounded-md bg-paper-2 p-3 text-[0.75rem] leading-relaxed text-ink-2">{JSON.stringify(data, null, 2)}</pre>
  );
}

export function PipelineTrace({ trace, finished }: { trace: TraceStep[]; finished: boolean }) {
  const byKey = new Map(trace.map((t) => [t.key, t]));
  const rows = PLANNED.map((p) => byKey.get(p.key) ?? null);
  const extra = trace.filter((t) => !PLANNED.some((p) => p.key === t.key) && t.key !== "backfill");
  const backfill = trace.filter((t) => t.key === "backfill");

  return (
    <ol className="relative grid gap-0">
      {PLANNED.map((p, i) => {
        const step = rows[i];
        const status = step?.status ?? (finished ? "skipped" : "pending");
        const actor = ACTOR[step?.actor ?? p.actor];
        const isLast = i === PLANNED.length - 1;
        return (
          <li key={p.key} className="grid grid-cols-[2rem_1fr] gap-3">
            <div className="relative flex justify-center">
              {!isLast && <span aria-hidden className={`absolute top-8 bottom-0 w-[3px] ${step && status !== "running" ? "bg-ink" : "bg-rule"}`} />}
              <span
                className={`relative z-10 mt-1 grid size-7 place-items-center rounded-full border-[3px] text-white ${
                  status === "ok" ? "border-ink bg-ink" :
                  status === "warn" ? "border-gold bg-gold" :
                  status === "failed" ? "border-red bg-red" :
                  status === "running" ? "station-running border-red bg-sheet" :
                  "border-rule-strong bg-sheet"
                }`}
              >
                {status === "ok" && <Check aria-hidden size={14} strokeWidth={3.5} />}
                {status === "warn" && <AlertTriangle aria-hidden size={13} strokeWidth={3} />}
                {status === "failed" && <X aria-hidden size={14} strokeWidth={3.5} />}
              </span>
            </div>
            <div className={`min-w-0 pb-5 ${status === "pending" || status === "skipped" ? "opacity-45" : ""}`}>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <h3 className="text-[1rem] font-semibold">{step?.title ?? p.title}</h3>
                <span className={`rounded px-1.5 py-0.5 text-[0.7rem] font-bold ${actor.cls}`}>{actor.label}</span>
                {step?.ms != null && <span className="num text-[0.9rem] text-ink-3">{(step.ms / 1000).toFixed(step.ms < 1000 ? 2 : 1)} วิ</span>}
                {status === "running" && <span className="text-[0.85rem] font-medium text-red">กำลังทำ…</span>}
                {status === "skipped" && <span className="text-[0.8rem] text-ink-3">ข้าม</span>}
              </div>
              {step?.detail && <p className="mt-0.5 text-[0.9rem] text-ink-2">{step.detail}</p>}
              {step?.provider && <p className="text-[0.75rem] text-ink-3">{step.provider}</p>}
              {step?.data != null && (
                <details className="group mt-2">
                  <summary className="inline-flex min-h-9 cursor-pointer list-none items-center gap-1 text-[0.85rem] font-semibold text-ink-2 hover:text-ink">
                    <ChevronDown aria-hidden size={16} className="transition-transform group-open:rotate-180" />
                    ดูเบื้องหลัง
                  </summary>
                  <div className="mt-2"><StepData step={step} /></div>
                </details>
              )}
            </div>
          </li>
        );
      })}
      {extra.map((t) => (
        <li key={t.key} className="ml-11 rounded-md bg-red-wash px-3 py-2 text-[0.88rem] text-red-deep">{t.title}: {t.detail}</li>
      ))}
      {backfill.length > 0 && (
        <li className="ml-11 mt-1 grid gap-1.5">
          <p className="text-[0.92rem] font-semibold">จับคู่ย้อนหลังตอนสมัคร/แก้บ้าน</p>
          {backfill.map((t, i) => (
            <p key={i} className={`rounded-md px-3 py-1.5 text-[0.85rem] ${t.status === "warn" ? "bg-gold-wash text-tool" : "bg-paper-2 text-ink-2"}`}>
              <span className="num mr-2 text-ink-3">{hhmm(t.started_at)}</span>{t.detail}
            </p>
          ))}
        </li>
      )}
    </ol>
  );
}
