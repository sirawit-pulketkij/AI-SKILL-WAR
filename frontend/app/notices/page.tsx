"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { api, type FeedItem } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { useMyHouseholds } from "@/lib/useMyHouseholds";
import { CategoryBadge, LevelBadge, Notice as Callout } from "@/components/ui";

/** Every notice that affects any household on this device, and nothing else. */
export default function MyNoticesPage() {
  const { list } = useMyHouseholds();
  const [rows, setRows] = useState<{ hid: string; name: string; item: FeedItem }[] | null>(null);

  useEffect(() => {
    if (!list) return;
    Promise.all(list.map((h) => api.feed(h.id).then((f) => f.items.map((item) => ({ hid: h.id, name: h.name, item }))).catch(() => [])))
      .then((all) => setRows(all.flat().sort((a, b) => (a.item.notice.windows[0]?.start ?? "").localeCompare(b.item.notice.windows[0]?.start ?? ""))));
  }, [list]);

  return (
    <div>
      <h1 className="text-[1.6rem] font-bold tracking-tight">ประกาศที่กระทบบ้านของฉัน</h1>
      <p className="mt-1 text-ink-2">ระบบแสดงเฉพาะประกาศที่โดนบ้านของคุณจริง ประกาศอื่นจะไม่ขึ้นที่นี่</p>
      {list && list.length === 0 && <div className="mt-5"><Callout>ยังไม่มีบ้านในเครื่องนี้ เพิ่มบ้านที่แท็บ “บ้าน” ก่อน</Callout></div>}
      {rows && rows.filter((r) => !r.item.expired).length === 0 && list && list.length > 0 && <div className="mt-5"><Callout>ยังไม่มีประกาศที่กระทบบ้านของคุณ ความเงียบคือคำตอบว่าปกติ</Callout></div>}
      <ul className="mt-5 grid gap-3">
        {rows?.filter((r) => !r.item.expired).map(({ hid, name, item }) => (
          <li key={`${hid}-${item.id}`}>
            <Link href={`/households/${hid}/notices/${item.id}`} className="flex items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3.5 hover:border-ink-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><CategoryBadge category={item.notice.category} /><LevelBadge level={item.impact.level} /></div>
                <p className="mt-1 font-semibold leading-snug">{item.plan?.headline ?? item.notice.title}</p>
                <p className="text-[0.8rem] text-ink-3">
                  {name}{item.notice.windows[0] ? ` · ${shortDate(item.notice.windows[0].start)} ${hhmm(item.notice.windows[0].start)}` : ""}
                </p>
              </div>
              <ChevronRight aria-hidden size={18} className="text-ink-3" />
            </Link>
          </li>
        ))}
      </ul>
      {rows?.some((r) => r.item.expired) && (
        <details className="mt-8">
          <summary className="min-h-10 cursor-pointer font-semibold text-ink-2">ผ่านไปแล้ว ({rows.filter((r) => r.item.expired).length})</summary>
          <ul className="mt-3 grid gap-2 opacity-70">
            {rows.filter((r) => r.item.expired).map(({ hid, name, item }) => (
              <li key={`${hid}-${item.id}`}>
                <Link href={`/households/${hid}/notices/${item.id}`} className="block rounded-[var(--radius-control)] border border-rule bg-sheet px-4 py-2.5 hover:border-ink-3">
                  <span className="font-semibold">{item.notice.title}</span>
                  <span className="block text-[0.8rem] text-ink-3">{name}{item.notice.windows[0] ? ` · ${shortDate(item.notice.windows[0].start)}` : ""}</span>
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
