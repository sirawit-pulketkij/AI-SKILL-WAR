"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ChevronRight, SlidersHorizontal } from "lucide-react";
import { api, type FeedItem } from "@/lib/api";
import { CATEGORY_TH, hhmm, shortDate } from "@/lib/thai";
import { useMyHouseholds } from "@/lib/useMyHouseholds";
import { BottomSheet } from "@/components/BottomSheet";
import { Button, CategoryBadge, Chip, LevelBadge, Notice as Callout } from "@/components/ui";

interface Row { hid: string; name: string; district: string; item: FeedItem }
interface Filters { category: string | null; district: string | null; days: number | null }

const NO_FILTERS: Filters = { category: null, district: null, days: null };
const CATEGORIES = ["water", "power", "road", "pm25"] as const;
const RANGES = [{ days: 7, label: "7 วันข้างหน้า" }, { days: 30, label: "30 วันข้างหน้า" }];

function matches(r: Row, f: Filters, now: number): boolean {
  if (f.category && r.item.notice.category !== f.category) return false;
  if (f.district && r.district !== f.district) return false;
  if (f.days != null) {
    const start = r.item.notice.windows[0]?.start;
    if (start && new Date(start).getTime() > now + f.days * 86_400_000) return false;
  }
  return true;
}

function FilterGroups({ value, onChange, districts, rows }: { value: Filters; onChange: (f: Filters) => void; districts: string[]; rows: Row[] }) {
  const count = (c: string) => rows.filter((r) => r.item.notice.category === c).length;
  return (
    <div className="grid gap-6">
      <fieldset>
        <legend className="mb-2 text-[0.92rem] font-semibold">ประเภท</legend>
        <div className="flex flex-wrap gap-2">
          <Chip selected={value.category === null} onClick={() => onChange({ ...value, category: null })}>ทั้งหมด</Chip>
          {CATEGORIES.map((c) => (
            <Chip key={c} selected={value.category === c} onClick={() => onChange({ ...value, category: value.category === c ? null : c })}>
              {CATEGORY_TH[c]} <span className="num">({count(c)})</span>
            </Chip>
          ))}
        </div>
      </fieldset>
      {districts.length > 1 && (
        <fieldset>
          <legend className="mb-2 text-[0.92rem] font-semibold">เขตของบ้าน</legend>
          <div className="flex flex-wrap gap-2">
            <Chip selected={value.district === null} onClick={() => onChange({ ...value, district: null })}>ทุกเขต</Chip>
            {districts.map((d) => (
              <Chip key={d} selected={value.district === d} onClick={() => onChange({ ...value, district: value.district === d ? null : d })}>เขต{d}</Chip>
            ))}
          </div>
        </fieldset>
      )}
      <fieldset>
        <legend className="mb-2 text-[0.92rem] font-semibold">ช่วงวัน</legend>
        <div className="flex flex-wrap gap-2">
          <Chip selected={value.days === null} onClick={() => onChange({ ...value, days: null })}>ทุกวัน</Chip>
          {RANGES.map((r) => (
            <Chip key={r.days} selected={value.days === r.days} onClick={() => onChange({ ...value, days: value.days === r.days ? null : r.days })}>{r.label}</Chip>
          ))}
        </div>
      </fieldset>
    </div>
  );
}

/** Every notice that affects any household on this device, and nothing else. */
export default function MyNoticesPage() {
  const { list } = useMyHouseholds();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [failed, setFailed] = useState(0);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [now] = useState(() => Date.now());

  useEffect(() => {
    if (!list) return;
    Promise.all(list.map((h) => api.feed(h.id)
      .then((f) => f.items.map((item) => ({ hid: h.id, name: h.name, district: h.district, item })))
      .catch(() => null)))
      .then((all) => {
        // A household whose feed failed is counted, so the page never claims silence it did not check.
        setFailed(all.filter((x) => x === null).length);
        setRows(all.flatMap((x) => x ?? []).sort((a, b) => (a.item.notice.windows[0]?.start ?? "").localeCompare(b.item.notice.windows[0]?.start ?? "")));
      });
  }, [list]);

  // The sheet belongs to the phone layout; past lg the sidebar shows the same filters.
  useEffect(() => {
    if (!sheetOpen) return;
    const mq = window.matchMedia("(min-width: 1024px)");
    const close = () => { if (mq.matches) setSheetOpen(false); };
    close();
    mq.addEventListener("change", close);
    return () => mq.removeEventListener("change", close);
  }, [sheetOpen]);

  const districts = useMemo(() => [...new Set((list ?? []).map((h) => h.district))].sort((a, b) => a.localeCompare(b, "th")), [list]);
  const current = (rows ?? []).filter((r) => !r.item.expired);
  const past = (rows ?? []).filter((r) => r.item.expired);
  const shown = current.filter((r) => matches(r, filters, now));
  const shownPast = past.filter((r) => matches(r, { ...filters, days: null }, now));
  const active = [filters.category, filters.district, filters.days].filter((x) => x !== null).length;
  const hasData = !!list && list.length > 0 && !!rows && rows.length > 0;
  const filterable = current.length > 0;

  return (
    <div>
      <h1 className="text-[1.6rem] font-bold tracking-tight">ประกาศที่กระทบบ้านของฉัน</h1>
      <p className="mt-1 max-w-[640px] text-ink-2">ระบบแสดงเฉพาะประกาศที่โดนบ้านของคุณจริง ประกาศอื่นจะไม่ขึ้นที่นี่</p>

      {list && list.length === 0 && <div className="mt-5 max-w-[640px]"><Callout>ยังไม่มีบ้านในเครื่องนี้ เพิ่มบ้านที่แท็บ “บ้าน” ก่อน</Callout></div>}
      {failed > 0 && <div className="mt-5 max-w-[640px]"><Callout tone="error">โหลดประกาศของบ้าน {failed} หลังไม่สำเร็จ ลองเปิดหน้านี้ใหม่อีกครั้ง</Callout></div>}
      {list && list.length > 0 && !rows && <p className="mt-5 text-ink-3" role="status">กำลังโหลด…</p>}
      {rows && current.length === 0 && failed === 0 && list && list.length > 0 && (
        <div className="mt-5 max-w-[640px]"><Callout>ยังไม่มีประกาศที่กระทบบ้านของคุณ ความเงียบคือคำตอบว่าปกติ</Callout></div>
      )}

      {hasData && (
        <div className={`mt-5 ${filterable ? "lg:mt-8 lg:grid lg:grid-cols-[240px_minmax(0,1fr)] lg:items-start lg:gap-10" : "max-w-[640px]"}`}>
          {filterable && <aside aria-label="ตัวกรอง" className="hidden lg:sticky lg:top-[88px] lg:block">
            <div className="flex items-baseline justify-between gap-3">
              <h2 className="text-[1.05rem] font-bold">ตัวกรอง</h2>
              {active > 0 && <button onClick={() => setFilters(NO_FILTERS)} className="min-h-11 text-[0.88rem] font-semibold text-ink-2 underline">ล้างทั้งหมด</button>}
            </div>
            <div className="mt-3"><FilterGroups value={filters} onChange={setFilters} districts={districts} rows={current} /></div>
          </aside>}

          <div className="min-w-0">
            {/* Phone and tablet: category chips in one scrolling row, everything else in the filter sheet. */}
            {filterable && <>
            <div className="mb-4 flex items-center gap-2 lg:hidden">
              <div className="-ml-4 min-w-0 flex-1 overflow-x-auto pl-4">
                <div className="flex w-max gap-2 pr-2">
                  <Chip selected={filters.category === null} onClick={() => setFilters({ ...filters, category: null })}>ทั้งหมด</Chip>
                  {CATEGORIES.filter((c) => current.some((r) => r.item.notice.category === c)).map((c) => (
                    <Chip key={c} selected={filters.category === c} onClick={() => setFilters({ ...filters, category: filters.category === c ? null : c })}>{CATEGORY_TH[c]}</Chip>
                  ))}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSheetOpen(true)}
                className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-rule-strong bg-sheet px-4 text-[0.95rem] font-semibold hover:border-ink-3"
              >
                <SlidersHorizontal aria-hidden size={17} /> ตัวกรอง{active > 0 && <span className="num grid size-6 place-items-center rounded-full bg-red text-[0.85rem] text-white">{active}</span>}
              </button>
            </div>

            <p className="mb-3 text-[0.88rem] text-ink-3" aria-live="polite">
              แสดง <span className="num font-semibold text-ink-2">{shown.length}</span> จาก <span className="num">{current.length}</span> ประกาศ
            </p>
            </>}
            {shown.length === 0 && current.length > 0 && (
              <Callout>
                ไม่มีประกาศที่ตรงกับตัวกรองนี้{" "}
                <button onClick={() => setFilters(NO_FILTERS)} className="min-h-11 font-semibold text-ink underline">ล้างตัวกรอง</button>
              </Callout>
            )}
            <ul className="grid gap-3">
              {shown.map(({ hid, name, item }) => (
                <li key={`${hid}-${item.id}`}>
                  <Link href={`/households/${hid}/notices/${item.id}`} className="flex items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3.5 hover:border-ink-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2"><CategoryBadge category={item.notice.category} /><LevelBadge level={item.impact.level} /></div>
                      <p className="mt-1 font-semibold leading-snug">{item.plan?.headline ?? item.notice.title}</p>
                      <p className="text-[0.8rem] text-ink-3">
                        {name}{item.notice.windows[0] ? ` · ${shortDate(item.notice.windows[0].start)} ${hhmm(item.notice.windows[0].start)}` : ""}
                      </p>
                    </div>
                    <ChevronRight aria-hidden size={18} className="shrink-0 text-ink-3" />
                  </Link>
                </li>
              ))}
            </ul>

            {shownPast.length > 0 && (
              <details className="mt-8">
                <summary className="min-h-11 cursor-pointer py-2.5 font-semibold text-ink-2">ผ่านไปแล้ว ({shownPast.length})</summary>
                <ul className="mt-3 grid gap-2 opacity-70">
                  {shownPast.map(({ hid, name, item }) => (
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
        </div>
      )}

      <BottomSheet open={sheetOpen} onClose={() => setSheetOpen(false)} title="ตัวกรอง">
        <FilterGroups value={filters} onChange={setFilters} districts={districts} rows={current} />
        <div className="mt-6 grid grid-cols-[auto_1fr] gap-2">
          <Button variant="secondary" onClick={() => setFilters(NO_FILTERS)} disabled={active === 0}>ล้าง</Button>
          <Button onClick={() => setSheetOpen(false)}>ดู {shown.length} ประกาศ</Button>
        </div>
      </BottomSheet>
    </div>
  );
}
