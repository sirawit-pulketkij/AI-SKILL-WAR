"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { api, type FeedItem, type Household } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { MapView } from "@/components/MapView";
import { PlanSheet } from "@/components/PlanSheet";
import { CategoryBadge, Notice as Callout, SectionTitle } from "@/components/ui";

/** A notice as one household sees it: public notice facts, its own impact and plan. No raw text, no trace, no other homes. */
export default function MyNoticePage() {
  const { id, nid } = useParams<{ id: string; nid: string }>();
  const [item, setItem] = useState<FeedItem | null>(null);
  const [h, setH] = useState<Household | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.feedItem(id, nid), api.household(id)])
      .then(([f, hh]) => { setItem(f); setH(hh); })
      .catch((e) => setError(e.message));
    api.reference().then((r) => setLabels(r.needs)).catch(() => {});
  }, [id, nid]);

  const geometries = useMemo(() => (item?.notice.geometries ?? []).map((g) => g.geojson).filter(Boolean) as GeoJSON.Geometry[], [item]);

  if (error) {
    return (
      <div className="grid gap-4">
        <Callout tone="error">{error}</Callout>
        <Link href={`/households/${id}`} className="inline-flex min-h-11 items-center gap-1 font-semibold text-ink-2 underline"><ArrowLeft aria-hidden size={16} /> กลับไปหน้าบ้าน</Link>
      </div>
    );
  }
  if (!item || !h) return <p className="text-ink-3">กำลังโหลด…</p>;
  const s = item.notice;
  const w = s.windows[0];
  // Verbatim lines from the original notice (each extracted area carries its evidence quote).
  const quotes = [...new Set(s.areas.map((a) => a.evidence).filter(Boolean))];

  return (
    <div>
      <Link href={`/households/${id}`} className="mb-3 inline-flex min-h-10 items-center gap-1 text-[0.9rem] font-semibold text-ink-2"><ArrowLeft aria-hidden size={16} /> {h.name}</Link>
      <div className="flex flex-wrap items-center gap-2">
        <CategoryBadge category={s.category} />
        {s.agency && <span className="text-[0.85rem] text-ink-3">{s.agency}</span>}
      </div>
      <h1 className="mt-2 break-words text-[1.6rem] font-bold leading-tight tracking-tight text-balance">{s.title}</h1>
      {w && (
        <p className="mt-1 text-ink-2">
          {shortDate(w.start)} · {w.all_day ? "ทั้งวัน" : <span className="num text-[1.25rem] font-bold text-ink">{hhmm(w.start)}–{hhmm(w.end)}</span>}
        </p>
      )}
      <div className="mt-5">
        <MapView geometries={geometries} markers={[{ id: h.id, lat: h.lat, lng: h.lng, label: "บ้านของคุณ", color: "#d21f26", strong: true }]} height={240} />
      </div>
      <SectionTitle>สิ่งที่บ้านนี้ต้องทำ</SectionTitle>
      <PlanSheet hid={id} household={h} impact={item.impact} plan={item.plan} notice={s} needLabels={labels} />
      {!item.plan && (
        <>
          <SectionTitle>ข้อความจากประกาศ</SectionTitle>
          {s.reason && <p className="mb-3 text-ink-2"><span className="font-semibold text-ink">สาเหตุ</span> {s.reason}</p>}
          {quotes.length > 0 ? (
            <>
              <ul className="grid gap-2 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4 font-doc text-[1rem] leading-relaxed text-ink">
                {quotes.map((q) => <li key={q} className="break-words">“{q}”</li>)}
              </ul>
              <p className="mt-2 text-[0.82rem] text-ink-3">ยกมาตรงตามประกาศ{s.source_url ? " อ่านฉบับเต็มได้ที่ลิงก์ที่มาด้านล่าง" : ""}</p>
            </>
          ) : (
            <p className="text-ink-2">{s.source_url ? "อ่านประกาศฉบับเต็มได้ที่ลิงก์ที่มาด้านล่าง" : "ติดต่อหน่วยงานที่ออกประกาศเพื่อดูรายละเอียด"}</p>
          )}
        </>
      )}
      {s.agency_advice.length > 0 && (
        <>
          <SectionTitle>คำแนะนำจากหน่วยงาน</SectionTitle>
          <ul className="list-disc space-y-1 pl-5 text-ink-2">{s.agency_advice.map((a, i) => <li key={i}>{a}</li>)}</ul>
        </>
      )}
      {s.source_url && <p className="mt-6 text-[0.85rem]"><a href={s.source_url} target="_blank" rel="noreferrer" className="break-all text-red underline">ที่มา: {s.source_url}</a></p>}
    </div>
  );
}
