"use client";

import { BellRing, CalendarPlus, CheckCircle2 } from "lucide-react";
import type { HouseholdPlan, Impact, NoticeHousehold, NoticeStructured } from "@/lib/api";
import { icsUrl } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { DaySheet } from "./DaySheet";
import { LevelBadge } from "./ui";

const PRIORITY = {
  critical: { label: "สำคัญมาก", cls: "bg-red text-white" },
  important: { label: "ควรทำ", cls: "bg-ink text-white" },
  nice: { label: "ถ้าสะดวก", cls: "bg-paper-2 text-ink-2" },
};

export function PlanSheet({ hid, household, impact, plan, notice, needLabels, delay = 0 }: {
  hid: string; household: Pick<NoticeHousehold, "name" | "google_connected"> & { ics_token?: string | null };
  impact: Impact; plan: HouseholdPlan | null | undefined; notice: Pick<NoticeStructured, "windows">;
  needLabels: Record<string, string>; delay?: number;
}) {
  const w = notice.windows[0];
  return (
    <div className="animate-drop" style={{ animationDelay: `${delay}ms` }}>
      <DaySheet
        date={w.start}
        size="md"
        stacked
        footer={<>
        {plan ? (
          <>
            <p className="text-[1.12rem] font-bold leading-snug text-balance">{plan.headline}</p>
            <p className="mt-1 whitespace-pre-line text-[0.92rem] text-ink-2">{plan.summary}</p>
            <ol className="mt-4 grid gap-2.5">
              {plan.actions.map((a, i) => (
                <li key={i} className="grid grid-cols-[3.6rem_1fr] gap-3 border-t border-rule pt-2.5">
                  <div className="text-right">
                    <p className="num text-[1.35rem] font-bold leading-none">{hhmm(a.at)}</p>
                    <p className="mt-0.5 text-[0.78rem] text-ink-3">{shortDate(a.at)}</p>
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="font-semibold leading-snug">{a.title}</p>
                      <span className={`rounded px-1.5 py-0.5 text-[0.75rem] font-bold ${PRIORITY[a.priority].cls}`}>{PRIORITY[a.priority].label}</span>
                    </div>
                    <p className="text-[0.88rem] text-ink-2">{a.detail}</p>
                    <p className="mt-1 flex flex-wrap gap-1">
                      {a.addresses.map((n) => (
                        <span key={n} className="rounded-full bg-paper-2 px-2 py-0.5 text-[0.78rem] text-ink-2">
                          {n === "household" ? "ทั้งบ้าน" : needLabels[n] ?? n}
                        </span>
                      ))}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
            {plan.coverage_repaired && (
              <p className="mt-3 flex items-start gap-1.5 rounded-md bg-ai-wash px-2.5 py-2 text-[0.8rem] text-ai">
                <CheckCircle2 aria-hidden size={15} className="mt-0.5 shrink-0" />
                ร่างแรกของ AI ขาดเรื่องสำคัญของบ้านนี้ ระบบตรวจเจอและให้ AI เขียนใหม่จนครบ
              </p>
            )}
          </>
        ) : (
          <p className="mt-3 text-[0.92rem] text-ink-2">ระบบเขียนแผนของบ้านนี้ไม่สำเร็จ ดูรายละเอียดประกาศด้านล่าง</p>
        )}
        <details className="mt-3 text-[0.85rem]">
          <summary className="flex min-h-11 cursor-pointer items-center font-semibold text-ink-2">ทำไมเป็นบ้านนี้</summary>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-ink-2">{impact.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </details>
        <div className="mt-3 flex flex-wrap gap-2">
          {household.ics_token && (
            <a href={icsUrl({ ics_token: household.ics_token }, hid, true)} className="inline-flex min-h-11 items-center gap-1.5 rounded-[var(--radius-control)] border border-rule-strong px-3.5 text-[0.9rem] font-semibold hover:border-ink-3">
              <CalendarPlus aria-hidden size={17} /> เพิ่มลงปฏิทิน (.ics)
            </a>
          )}
          {household.google_connected && <span className="inline-flex min-h-11 items-center gap-1.5 text-[0.85rem] font-semibold text-ai"><CheckCircle2 aria-hidden size={16} /> ส่งเข้า Google Calendar แล้ว</span>}
        </div>
        </>}
      >
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[0.95rem] font-bold">{household.name}</p>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
          <LevelBadge level={impact.level} />
          {impact.urgent && <span className="inline-flex items-center gap-1 text-[0.8rem] font-bold text-red"><BellRing aria-hidden size={14} /> เตือนด่วน</span>}
          <span className="text-[0.78rem] text-ink-3">ความมั่นใจ <span className="num text-[0.9rem]">{impact.confidence.toFixed(2)}</span></span>
        </div>
      </DaySheet>
    </div>
  );
}
