"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { api, type CalEvent, type FeedItem } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { useMyHouseholds } from "@/lib/useMyHouseholds";
import { BottomSheet } from "@/components/BottomSheet";
import { FeedDetail } from "@/components/FeedDetail";
import { TearCalendar, type CalendarStatus } from "@/components/TearCalendar";
import { WeekAgenda } from "@/components/WeekAgenda";
import { CategoryBadge, LevelBadge, SectionTitle } from "@/components/ui";

/** The notice picked on this page, kept in ?n= so a reload or a shared link opens the same detail. */
function readSelected(): string | null {
  return new URLSearchParams(window.location.search).get("n");
}
function writeSelected(id: string | null) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("n", id);
  else url.searchParams.delete("n");
  window.history.replaceState(null, "", url);
}

export default function TodayPage() {
  const router = useRouter();
  const { list, active, setActive } = useMyHouseholds();
  // One result per household; a result for another household (or none yet) means "still loading".
  // A failed load is kept as an error so the calendar never shows silence it did not verify.
  const [result, setResult] = useState<
    { hid: string; ok: true; events: CalEvent[]; feed: FeedItem[]; checkedAt: string } | { hid: string; ok: false } | null
  >(null);
  const [attempt, setAttempt] = useState(0);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [picked, setPicked] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  useEffect(() => { queueMicrotask(() => setPicked(readSelected())); }, []);
  useEffect(() => { api.reference().then((r) => setLabels(r.needs)).catch(() => {}); }, []);

  useEffect(() => {
    if (!active) return;
    let live = true;
    Promise.all([api.events(active), api.feed(active)])
      .then(([events, f]) => { if (live) setResult({ hid: active, ok: true, events, feed: f.items, checkedAt: new Date().toISOString() }); })
      .catch(() => { if (live) setResult({ hid: active, ok: false }); });
    return () => { live = false; };
  }, [active, attempt]);

  // The sheet is the phone layout only: if the window widens past lg while it is open, the side panel takes over.
  useEffect(() => {
    if (!sheetOpen) return;
    const mq = window.matchMedia("(min-width: 1024px)");
    const close = () => { if (mq.matches) setSheetOpen(false); };
    close();
    mq.addEventListener("change", close);
    return () => mq.removeEventListener("change", close);
  }, [sheetOpen]);

  const mine = result && result.hid === active ? result : null;
  const events = mine?.ok ? mine.events : [];
  const feed = mine?.ok ? mine.feed : [];
  const inEffect = feed.filter((f) => !f.expired);
  const status: CalendarStatus = !mine
    ? { state: "loading" }
    : mine.ok
      ? { state: "ok", checkedAt: mine.checkedAt }
      : { state: "error", retry: () => { setResult(null); setAttempt((n) => n + 1); } };
  // A pick from another household (or an expired notice) falls back to the first notice still in effect.
  const pickedItem = feed.find((f) => f.id === picked) ?? null;
  const selected = (pickedItem && !pickedItem.expired ? pickedItem : null) ?? inEffect[0] ?? null;

  function select(id: string) {
    setPicked(id);
    writeSelected(id);
  }
  function openSheet(id: string) {
    if (!feed.some((f) => f.id === id)) {
      if (active) router.push(`/households/${active}/notices/${id}`);
      return;
    }
    select(id);
    setSheetOpen(true);
  }

  if (!list) return <p className="text-ink-3">กำลังโหลด…</p>;

  if (list.length === 0) {
    return (
      <div className="mx-auto max-w-[640px]">
        <h1 className="text-[1.75rem] font-bold leading-tight tracking-tight text-balance">รู้ก่อนน้ำไม่ไหล ไฟดับ ถนนปิด แถวบ้านคุณ</h1>
        <p className="mt-2 text-ink-2">ปฏิทินเมืองให้ AI อ่านประกาศของ กปน. กฟน. และ กทม. บอกว่าบ้านคุณโดนไหม ต้องเตรียมอะไร แล้ววางลงปฏิทินที่คุณเปิดอยู่ทุกวัน</p>
        <Link href="/households/new" className="mt-6 flex min-h-12 items-center justify-center rounded-[var(--radius-control)] bg-red px-5 font-semibold text-white hover:bg-red-deep">ตั้งค่าบ้านของคุณ (1 นาที)</Link>
        <p className="mt-4 text-center text-[0.88rem] text-ink-3">มีลิงก์บ้านจากเครื่องอื่นอยู่แล้ว? เปิดลิงก์นั้นบนเครื่องนี้ได้เลย</p>
      </div>
    );
  }

  const current = list.find((h) => h.id === active);
  const sheetItem = sheetOpen ? pickedItem : null;

  return (
    <div>
      {list.length > 1 && (
        <div className="-mx-4 mb-5 overflow-x-auto px-4">
          <div role="tablist" aria-label="เลือกบ้าน" className="flex w-max gap-2">
            {list.map((h) => (
              <button key={h.id} role="tab" aria-selected={h.id === active} onClick={() => setActive(h.id)}
                className={`min-h-11 whitespace-nowrap rounded-full border px-3.5 text-[0.88rem] font-semibold transition-colors ${h.id === active ? "border-ink bg-ink text-white" : "border-rule-strong bg-sheet text-ink-2 hover:border-ink-3"}`}>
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

      {/* Phone and tablet: today's tear-off sheet, the notice list; a tap opens the detail as a bottom sheet. */}
      <div className="mx-auto max-w-[640px] lg:hidden">
        {active && <TearCalendar events={events} hid={active} status={status} onSelect={openSheet} />}
        {inEffect.length > 0 && (
          <>
            <SectionTitle>ประกาศที่กระทบบ้านนี้</SectionTitle>
            <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet">
              {inEffect.map((f) => (
                <li key={f.id}>
                  <button type="button" onClick={() => openSheet(f.id)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-paper-2">
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2"><CategoryBadge category={f.notice.category} /><LevelBadge level={f.impact.level} /></span>
                      <span className="mt-1 block font-semibold leading-snug text-pretty">{f.plan?.headline ?? f.notice.title}</span>
                      {f.notice.windows[0] && <span className="block text-[0.8rem] text-ink-3">{shortDate(f.notice.windows[0].start)} · {hhmm(f.notice.windows[0].start)}</span>}
                    </span>
                    <ChevronRight aria-hidden size={18} className="shrink-0 text-ink-3" />
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      {/* Desktop: the week on the left, the picked notice on the right. */}
      <div className="hidden lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-start lg:gap-10">
        <WeekAgenda events={events} feed={feed} status={status} selected={selected?.id ?? null} onSelect={select} />
        <aside aria-label="รายละเอียดประกาศ" className="sticky top-[88px] max-h-[calc(100dvh-104px)] overflow-y-auto overscroll-contain pb-6 pr-1">
          {selected && current ? (
            <FeedDetail item={selected} household={current} needLabels={labels} />
          ) : status.state === "ok" && active ? (
            <TearCalendar events={events} hid={active} status={status} />
          ) : null}
        </aside>
      </div>

      <BottomSheet open={!!sheetItem} onClose={() => setSheetOpen(false)} title="รายละเอียดประกาศ">
        {sheetItem && current && <FeedDetail item={sheetItem} household={current} needLabels={labels} />}
      </BottomSheet>
    </div>
  );
}
