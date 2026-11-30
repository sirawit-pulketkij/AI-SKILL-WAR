"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { api, type CalEvent, type FeedItem } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { useMyHouseholds } from "@/lib/useMyHouseholds";
import { TearCalendar } from "@/components/TearCalendar";
import { CategoryBadge, LevelBadge, SectionTitle } from "@/components/ui";

export default function TodayPage() {
  const { list, active, setActive } = useMyHouseholds();
  const [events, setEvents] = useState<CalEvent[]>([]);
  const [feed, setFeed] = useState<FeedItem[]>([]);

  useEffect(() => {
    if (!active) return;
    api.events(active).then(setEvents).catch(() => setEvents([]));
    api.feed(active).then((f) => setFeed(f.items)).catch(() => setFeed([]));
  }, [active]);

  if (!list) return <p className="text-ink-3">กำลังโหลด…</p>;

  if (list.length === 0) {
    return (
      <div>
        <h1 className="text-[1.75rem] font-bold leading-tight tracking-tight text-balance">รู้ก่อนน้ำไม่ไหล ไฟดับ ถนนปิด แถวบ้านคุณ</h1>
        <p className="mt-2 text-ink-2">ปฏิทินเมืองให้ AI อ่านประกาศของ กปน. กฟน. และ กทม. บอกว่าบ้านคุณโดนไหม ต้องเตรียมอะไร แล้ววางลงปฏิทินที่คุณเปิดอยู่ทุกวัน</p>
        <Link href="/households/new" className="mt-6 flex min-h-12 items-center justify-center rounded-[var(--radius-control)] bg-red px-5 font-semibold text-white hover:bg-red-deep">ตั้งค่าบ้านของคุณ (1 นาที)</Link>
        <p className="mt-4 text-center text-[0.88rem] text-ink-3">มีลิงก์บ้านจากเครื่องอื่นอยู่แล้ว? เปิดลิงก์นั้นบนเครื่องนี้ได้เลย</p>
      </div>
    );
  }

  const current = list.find((h) => h.id === active);

  return (
    <div>
      {list.length > 1 && (
        <div className="-mx-4 mb-5 overflow-x-auto px-4">
          <div role="tablist" aria-label="เลือกบ้าน" className="flex w-max gap-2">
            {list.map((h) => (
              <button key={h.id} role="tab" aria-selected={h.id === active} onClick={() => setActive(h.id)}
                className={`min-h-10 whitespace-nowrap rounded-full border px-3.5 text-[0.88rem] font-semibold transition-colors ${h.id === active ? "border-ink bg-ink text-white" : "border-rule-strong bg-sheet text-ink-2 hover:border-ink-3"}`}>
                {h.name.split(" · ")[0]}
              </button>
            ))}
          </div>
        </div>
      )}

      {current && (
        <p className="mb-3 flex flex-wrap items-center gap-2 text-[0.92rem] text-ink-2">
          ปฏิทินของ <Link href={`/households/${current.id}`} className="font-semibold text-ink underline">{current.name}</Link>
        </p>
      )}

      <TearCalendar events={events} />

      {feed.some((f) => !f.expired) && active && (
        <>
          <SectionTitle>ประกาศที่กระทบบ้านนี้</SectionTitle>
          <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            {feed.filter((f) => !f.expired).map((f) => (
              <li key={f.id}>
                <Link href={`/households/${active}/notices/${f.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-paper-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2"><CategoryBadge category={f.notice.category} /><LevelBadge level={f.impact.level} /></div>
                    <p className="mt-1 truncate font-semibold">{f.plan?.headline ?? f.notice.title}</p>
                    {f.notice.windows[0] && <p className="text-[0.8rem] text-ink-3">{shortDate(f.notice.windows[0].start)} · {hhmm(f.notice.windows[0].start)}</p>}
                  </div>
                  <ChevronRight aria-hidden size={18} className="text-ink-3" />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
