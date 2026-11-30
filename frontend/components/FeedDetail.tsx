"use client";

import Link from "next/link";
import { ArrowRight, ExternalLink } from "lucide-react";
import type { FeedItem, Household } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { PlanSheet } from "./PlanSheet";
import { CategoryBadge } from "./ui";

/** One notice as this household sees it: what happens, what to do, where it came from. Used in the today panel and sheet. */
export function FeedDetail({ item, household, needLabels }: { item: FeedItem; household: Household; needLabels: Record<string, string> }) {
  const s = item.notice;
  const w = s.windows[0];
  return (
    <div className="pb-2">
      <div className="flex flex-wrap items-center gap-2">
        <CategoryBadge category={s.category} />
        {s.agency && <span className="text-[0.85rem] text-ink-3">{s.agency}</span>}
      </div>
      <h2 className="mt-2 break-words text-[1.35rem] font-bold leading-tight tracking-tight text-balance">{s.title}</h2>
      {w && (
        <p className="mt-1 text-ink-2">
          {shortDate(w.start)} · {w.all_day ? "ทั้งวัน" : <span className="num text-[1.2rem] font-bold text-ink">{hhmm(w.start)}–{hhmm(w.end)}</span>}
        </p>
      )}

      <h3 className="mb-3 mt-6 text-[1.05rem] font-bold">สิ่งที่บ้านนี้ต้องทำ</h3>
      <PlanSheet key={item.id} hid={household.id} household={household} impact={item.impact} plan={item.plan} notice={s} needLabels={needLabels} />

      {s.agency_advice.length > 0 && (
        <>
          <h3 className="mb-2 mt-7 text-[1.05rem] font-bold">คำแนะนำจากหน่วยงาน</h3>
          <ul className="list-disc space-y-1 pl-5 text-ink-2">{s.agency_advice.map((a, i) => <li key={i}>{a}</li>)}</ul>
        </>
      )}

      <div className="mt-6 grid gap-1 border-t border-rule pt-3">
        <Link href={`/households/${household.id}/notices/${item.id}`} className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-ink hover:underline">
          ดูแผนที่และข้อความจากประกาศ <ArrowRight aria-hidden size={17} />
        </Link>
        {s.source_url && (
          <a href={s.source_url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center gap-1.5 text-[0.9rem] text-red underline">
            <ExternalLink aria-hidden size={15} className="shrink-0" /> <span className="break-all">ที่มา: {s.source_url}</span>
          </a>
        )}
      </div>
    </div>
  );
}
