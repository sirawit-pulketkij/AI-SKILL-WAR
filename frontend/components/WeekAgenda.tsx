"use client";

import { useMemo } from "react";
import { Bell } from "lucide-react";
import type { CalEvent, FeedItem } from "@/lib/api";
import { bkk, dateKey, hhmm, TH_DAYS } from "@/lib/thai";
import { DaySheet } from "./DaySheet";
import { groupByDay, type CalendarStatus, type Day } from "./TearCalendar";
import { CategoryBadge } from "./ui";

const DAY_MS = 86_400_000;

/** The next seven Bangkok dates as YYYY-MM-DD, starting today. */
function weekKeys(todayKey: string): string[] {
  const noon = new Date(`${todayKey}T12:00:00+07:00`).getTime();
  return Array.from({ length: 7 }, (_, i) => dateKey(new Date(noon + i * DAY_MS).toISOString()));
}

function Banners({ day, feed, selected, onSelect }: { day: Day; feed: Map<string, FeedItem>; selected: string | null; onSelect: (id: string) => void }) {
  return (
    <ul className="-mx-2 grid gap-1">
      {day.banners.map((b) => {
        const item = feed.get(b.notice_id);
        const w = item?.notice.windows[0];
        const on = b.notice_id === selected;
        return (
          <li key={b.key}>
            <button
              type="button"
              aria-pressed={on}
              onClick={() => onSelect(b.notice_id)}
              className={`block min-h-11 w-full rounded-[var(--radius-control)] border px-2 py-2 text-left transition-colors ${on ? "border-red bg-red-wash" : "border-transparent hover:bg-paper-2"}`}
            >
              <span className="flex flex-wrap items-center gap-2">
                <CategoryBadge category={b.category} />
                {b.reminder_minutes != null && <Bell aria-label="มีเตือน" size={15} className="text-red" />}
                {w && !w.all_day && <span className="num text-[1rem] font-bold text-ink-2">{hhmm(w.start)}–{hhmm(w.end)}</span>}
              </span>
              <span className="mt-1 block font-semibold leading-snug">{item?.plan?.headline ?? b.title.replace(/^เมือง · /, "")}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Desktop agenda: every one of the next seven days, so quiet days are visible as quiet, then any later day that has
 * something. Only claims "nothing" once the household's events have loaded.
 */
export function WeekAgenda({ events, feed, status, selected, onSelect }: {
  events: CalEvent[]; feed: FeedItem[]; status: CalendarStatus; selected: string | null; onSelect: (noticeId: string) => void;
}) {
  const t = bkk(new Date());
  const todayKey = `${t.year}-${String(t.month + 1).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
  const days = useMemo(() => groupByDay(events, todayKey).filter((d) => d.banners.length > 0), [events, todayKey]);
  const byId = useMemo(() => new Map(feed.map((f) => [f.id, f])), [feed]);
  const week = weekKeys(todayKey);
  const byKey = new Map(days.map((d) => [d.key, d]));
  const later = days.filter((d) => d.key > week[6]);
  const loaded = status.state === "ok";

  return (
    <section aria-labelledby="agenda-title">
      <h2 id="agenda-title" className="mb-4 text-[1.2rem] font-bold tracking-tight">7 วันข้างหน้า</h2>
      {status.state === "loading" && <p className="text-ink-3" role="status">กำลังตรวจประกาศของบ้านนี้…</p>}
      {status.state === "error" && (
        <div role="alert">
          <p className="font-semibold text-red-deep">ตรวจประกาศไม่ได้ตอนนี้</p>
          <button onClick={status.retry} className="mt-2 inline-flex min-h-11 items-center rounded-[var(--radius-control)] border border-rule-strong bg-sheet px-4 text-[0.95rem] font-semibold hover:border-ink-3">ลองอีกครั้ง</button>
        </div>
      )}
      {loaded && (
        <ol className="grid gap-3">
          {week.map((k, i) => {
            const day = byKey.get(k);
            if (day) {
              return (
                <li key={k}>
                  <DaySheet date={k} size="md">
                    {i === 0 && <p className="mb-1 text-[0.82rem] font-bold text-red">วันนี้</p>}
                    <Banners day={day} feed={byId} selected={selected} onSelect={onSelect} />
                  </DaySheet>
                </li>
              );
            }
            const d = bkk(k);
            return (
              <li key={k} className="grid grid-cols-[4.25rem_1fr] items-center gap-4 rounded-[var(--radius-control)] border border-dashed border-rule-strong px-4 py-2">
                <span className="text-center">
                  <span className="block text-[0.75rem] font-semibold" style={{ color: d.weekday === 0 ? "var(--red)" : "var(--ink-3)" }}>{TH_DAYS[d.weekday]}</span>
                  <span className="num block text-[1.6rem] font-bold leading-none" style={{ color: d.weekday === 0 ? "var(--red)" : "var(--ink-2)" }}>{d.day}</span>
                </span>
                <span className="text-[0.92rem] text-ink-3">{i === 0 ? "วันนี้ไม่มีเรื่องกระทบบ้านคุณ" : "ไม่มีเรื่องกระทบบ้านคุณ"}</span>
              </li>
            );
          })}
        </ol>
      )}
      {loaded && later.length > 0 && (
        <>
          <h3 className="mb-3 mt-8 text-[1.05rem] font-bold">หลังจากนี้</h3>
          <ol className="grid gap-3">
            {later.map((day) => (
              <li key={day.key}>
                <DaySheet date={day.key} size="md">
                  <Banners day={day} feed={byId} selected={selected} onSelect={onSelect} />
                </DaySheet>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
