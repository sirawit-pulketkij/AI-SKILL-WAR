"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Bell, ChevronRight } from "lucide-react";
import type { CalEvent } from "@/lib/api";
import { bkk, dateKey, hhmm, shortDate } from "@/lib/thai";
import { DaySheet } from "./DaySheet";
import { CategoryBadge } from "./ui";

export interface Day { key: string; banners: CalEvent[]; actions: CalEvent[] }

export function groupByDay(events: CalEvent[], todayKey: string): Day[] {
  const days = new Map<string, Day>();
  for (const e of events) {
    const k = e.all_day ? e.start.slice(0, 10) : dateKey(e.start);
    if (k < todayKey) continue;
    const d = days.get(k) ?? { key: k, banners: [], actions: [] };
    (e.all_day ? d.banners : d.actions).push(e);
    days.set(k, d);
  }
  return [...days.values()].sort((a, b) => a.key.localeCompare(b.key)).map((d) => ({ ...d, actions: d.actions.sort((a, b) => a.start.localeCompare(b.start)) }));
}

/** A banner opens its notice page, or, when the parent passes onSelect, hands the notice id back (the today sheet). */
function BannerLink({ b, hid, onSelect, children }: { b: CalEvent; hid: string; onSelect?: (noticeId: string) => void; children: React.ReactNode }) {
  if (onSelect) {
    return <button type="button" onClick={() => onSelect(b.notice_id)} className="group block w-full text-left">{children}</button>;
  }
  return <Link href={`/households/${hid}/notices/${b.notice_id}`} className="group block">{children}</Link>;
}

function DayContent({ day, hid, onSelect }: { day: Day; hid: string; onSelect?: (noticeId: string) => void }) {
  return (
    <div className="grid gap-3">
      {day.banners.map((b) => (
        <BannerLink key={b.key} b={b} hid={hid} onSelect={onSelect}>
          <div className="flex flex-wrap items-center gap-2"><CategoryBadge category={b.category} />{b.reminder_minutes != null && <Bell aria-label="มีเตือน" size={15} className="text-red" />}</div>
          <p className="mt-1 font-semibold leading-snug group-hover:underline">{b.title.replace(/^เมือง · /, "")}</p>
          {b.actions && b.actions.length > 0 && (
            <ol className="mt-3 grid gap-2 border-t border-rule pt-3">
              {b.actions.map((a, i) => (
                <li key={i} className="grid grid-cols-[3.4rem_1fr] items-baseline gap-3">
                  <span className="text-right">
                    <span className="num block text-[1.3rem] font-bold leading-none">{hhmm(a.at)}</span>
                    {dateKey(a.at) !== day.key && <span className="text-[0.78rem] text-ink-3">{shortDate(a.at)}</span>}
                  </span>
                  <span className="leading-snug">{a.title}{a.priority === "critical" && <span className="ml-1.5 rounded bg-red px-1.5 py-0.5 text-[0.75rem] font-bold text-white">สำคัญมาก</span>}</span>
                </li>
              ))}
            </ol>
          )}
        </BannerLink>
      ))}
      {day.actions.length > 0 && (
        <ol className="grid gap-2 border-t border-rule pt-3">
          {day.actions.map((a) => (
            <li key={a.key} className="grid grid-cols-[3.4rem_1fr] items-baseline gap-3">
              <span className="num text-right text-[1.3rem] font-bold">{hhmm(a.start)}</span>
              <span className="leading-snug">{a.title.replace(/^เตรียมตัว · /, "")}{a.reminder_minutes != null && <Bell aria-label="มีเตือน" size={13} className="ml-1 inline text-red" />}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** What the empty sheet may claim. Silence is only shown once this household's events actually loaded. */
export type CalendarStatus =
  | { state: "loading" }
  | { state: "error"; retry: () => void }
  | { state: "ok"; checkedAt: string };

function EmptyDay({ status }: { status: CalendarStatus }) {
  if (status.state === "loading") {
    return <p className="text-center text-[0.95rem] text-ink-3" role="status">กำลังตรวจประกาศของบ้านนี้…</p>;
  }
  if (status.state === "error") {
    return (
      <div className="text-center" role="alert">
        <p className="text-[1.05rem] font-semibold text-red-deep">ตรวจประกาศไม่ได้ตอนนี้</p>
        <p className="mt-0.5 text-[0.92rem] text-ink-2">ยังบอกไม่ได้ว่าวันนี้มีเรื่องกระทบบ้านคุณไหม</p>
        <button onClick={status.retry} className="mt-3 inline-flex min-h-11 items-center rounded-[var(--radius-control)] border border-rule-strong bg-sheet px-4 text-[0.95rem] font-semibold hover:border-ink-3">
          ลองอีกครั้ง
        </button>
      </div>
    );
  }
  return (
    <div className="text-center">
      <p className="text-[1.05rem] font-semibold">วันนี้ไม่มีเรื่องกระทบบ้านคุณ</p>
      <p className="text-[0.88rem] text-ink-3">ความเงียบคือคำตอบว่าปกติ · ตรวจล่าสุด <span className="num font-semibold text-ink-2">{hhmm(status.checkedAt)}</span> น.</p>
    </div>
  );
}

/** Today's sheet on top; tear it off to reveal the next day that asks something of this household. */
export function TearCalendar({ events, hid, status, onSelect }: { events: CalEvent[]; hid: string; status: CalendarStatus; onSelect?: (noticeId: string) => void }) {
  const now = new Date();
  const t = bkk(now);
  const todayKey = `${t.year}-${String(t.month + 1).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
  const days = useMemo(() => groupByDay(events, todayKey), [events, todayKey]);
  const [index, setIndex] = useState(0);
  const [tearing, setTearing] = useState(false);

  const sheets: (Day | null)[] = days[0]?.key === todayKey ? days : [null, ...days];
  const current = sheets[Math.min(index, sheets.length - 1)];
  const nextDay = sheets[index + 1];

  function tear() {
    if (!nextDay || tearing) return;
    setTearing(true);
    setTimeout(() => { setIndex((i) => i + 1); setTearing(false); }, 400);
  }

  return (
    <div>
      <div className="relative">
        {nextDay && (
          <div className="absolute inset-0" aria-hidden>
            <DaySheet date={nextDay.key} stacked />
          </div>
        )}
        <div key={current?.key ?? "today"} className={`relative ${tearing ? "animate-tear" : index > 0 ? "animate-drop" : ""}`}>
          <DaySheet date={current?.key ?? now} stacked={!nextDay}>
            {current ? <DayContent day={current} hid={hid} onSelect={onSelect} /> : <EmptyDay status={status} />}
          </DaySheet>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between gap-3">
        {index > 0 ? <button onClick={() => setIndex(0)} className="min-h-11 text-[0.9rem] font-semibold text-ink-2 underline">กลับไปวันนี้</button> : <span />}
        {nextDay ? (
          <button onClick={tear} className="inline-flex min-h-11 items-center gap-1 rounded-full border border-rule-strong bg-sheet px-4 text-[0.92rem] font-semibold hover:border-ink-3">
            ฉีกไป {shortDate(nextDay.key)} <ChevronRight aria-hidden size={17} />
          </button>
        ) : days.length > 0 ? <span className="text-[0.85rem] text-ink-3">ไม่มีเรื่องหลังจากนี้</span> : null}
      </div>
    </div>
  );
}
