"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { CalendarCheck, ChevronRight, Copy, Download, KeyRound, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { api, icsUrl, type CalEvent, type FeedItem, type Household, type Health } from "@/lib/api";
import { activeHousehold, myHouseholds, openLink } from "@/lib/auth";
import { COMMUTE_TH, HOUSING_TH, WORK_TH, hhmm, shortDate } from "@/lib/thai";
import { TearCalendar } from "@/components/TearCalendar";
import { LineGroupBox } from "@/components/LineGroupBox";
import { Button, CategoryBadge, LevelBadge, Notice as Callout, SectionTitle } from "@/components/ui";

function HouseholdDetail() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const [h, setH] = useState<Household | null>(null);
  const [events, setEvents] = useState<CalEvent[]>([]);
  const [checkedAt, setCheckedAt] = useState<string | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<{ tone: "ok" | "error" | "info"; text: string } | null>(() => {
    const g = search.get("google");
    if (g === "connected") return { tone: "ok", text: "เชื่อม Google Calendar แล้ว เพิ่มปฏิทิน “ปฏิทินเมือง” ในบัญชีของคุณ" };
    if (g === "denied") return { tone: "info", text: "ยกเลิกการเชื่อม Google ใช้ลิงก์ปฏิทินด้านล่างแทนได้" };
    if (g === "error") return { tone: "error", text: "เชื่อม Google ไม่สำเร็จ ลองใหม่ หรือใช้ลิงก์ปฏิทินแทน" };
    if (search.get("created")) return { tone: "ok", text: "บันทึกบ้านแล้ว คัดลอก “ลิงก์บ้าน” ด้านล่างเก็บไว้ ใช้เปิดบ้านนี้บนเครื่องอื่น แล้วเลือกว่าจะรับนัดทางไหน" };
    return null;
  });
  const [syncing, setSyncing] = useState(false);
  const [webcal, setWebcal] = useState("");
  const [feed, setFeed] = useState<FeedItem[]>([]);
  const [connecting, setConnecting] = useState(false);
  const [removing, setRemoving] = useState(false);

  useEffect(() => {
    Promise.all([api.household(id), api.events(id), api.feed(id)])
      .then(([hh, ev, fd]) => {
        setH(hh); setEvents(ev); setFeed(fd.items); setCheckedAt(new Date().toISOString());
        setWebcal(`webcal://${window.location.host}${icsUrl(hh, id)}`);
      })
      .catch((e) => setMsg({ tone: "error", text: e instanceof Error ? e.message : "โหลดไม่สำเร็จ" }));
    api.health().then(setHealth).catch(() => {});
    api.reference().then((r) => setLabels(r.needs)).catch(() => {});
    if (myHouseholds.token(id)) activeHousehold.set(id);
  }, [id]);

  async function sync() {
    setSyncing(true);
    try { const s = await api.googleSync(id); setMsg({ tone: "ok", text: `ซิงก์แล้ว: สร้าง ${s.created} แก้ ${s.updated} ลบ ${s.deleted}` }); }
    catch (e) { setMsg({ tone: "error", text: e instanceof Error ? e.message : "ซิงก์ไม่สำเร็จ" }); }
    finally { setSyncing(false); }
  }

  async function remove() {
    if (!h || removing || !confirm(`ลบ “${h.name}” ออกจากระบบ?`)) return;
    setRemoving(true);
    try {
      await api.deleteHousehold(id);
      myHouseholds.remove(id);
      router.push("/households");
    } catch (e) {
      setMsg({ tone: "error", text: `ลบบ้านไม่สำเร็จ ${e instanceof Error ? e.message : "ลองอีกครั้ง"}` });
      setRemoving(false);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  async function copy(text: string, done: string) {
    try { await navigator.clipboard.writeText(text); setMsg({ tone: "ok", text: done }); }
    catch { setMsg({ tone: "info", text }); }
  }

  async function connectGoogle() {
    setConnecting(true);
    try { window.location.assign((await api.googleStart(id)).url); }
    catch (e) { setMsg({ tone: "error", text: e instanceof Error ? e.message : "เชื่อม Google ไม่สำเร็จ" }); setConnecting(false); }
  }

  if (!h) {
    if (!msg) return <p className="text-ink-3">กำลังโหลด…</p>;
    return (
      <div className="grid gap-4">
        <Callout tone="error">{msg.text}</Callout>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" className="min-h-11" onClick={() => window.location.reload()}>ลองอีกครั้ง</Button>
          <Link href="/households" className="inline-flex min-h-11 items-center px-2 font-semibold text-ink-2 underline">ไปหน้าบ้านของฉัน</Link>
        </div>
      </div>
    );
  }
  const needs = [...new Set([...h.needs, ...h.ai_needs])];

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="min-w-0 break-words text-[1.6rem] font-bold tracking-tight">{h.name}</h1>
      </div>
      <p className="mt-0.5 text-[0.92rem] text-ink-3">
        เขต{h.district}{h.road ? ` · ถ.${h.road}` : ""}{h.soi_number ? ` ซ.${h.soi_number}` : ""} · {HOUSING_TH[h.housing]}{h.floor ? ` ชั้น ${h.floor}` : ""}
      </p>
      {msg && <div className="mt-4"><Callout tone={msg.tone}>{msg.text}</Callout></div>}

      <div className="mt-6">
        <TearCalendar events={events} hid={id} status={checkedAt ? { state: "ok", checkedAt } : { state: "loading" }} />
      </div>

      {feed.some((f) => !f.expired) && (
        <>
          <SectionTitle>ประกาศที่กระทบบ้านนี้</SectionTitle>
          <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            {feed.filter((f) => !f.expired).map((f) => (
              <li key={f.id}>
                <Link href={`/households/${id}/notices/${f.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-paper-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2"><CategoryBadge category={f.notice.category} /><LevelBadge level={f.impact.level} /></div>
                    <p className="mt-1 font-semibold leading-snug text-pretty">{f.plan?.headline ?? f.notice.title}</p>
                    {f.notice.windows[0] && <p className="text-[0.8rem] text-ink-3">{shortDate(f.notice.windows[0].start)} · {hhmm(f.notice.windows[0].start)}–{hhmm(f.notice.windows[0].end)}</p>}
                  </div>
                  <ChevronRight aria-hidden size={18} className="text-ink-3" />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}

      <SectionTitle>รับนัดเข้าปฏิทิน</SectionTitle>
      <div className="grid gap-3">
        <div className="rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4">
          <p className="font-semibold">Google Calendar</p>
          <p className="mt-0.5 text-[0.88rem] text-ink-2">นัดเข้าเครื่องภายในไม่กี่วินาที พร้อมเสียงเตือน แอปสร้างปฏิทินแยกชื่อ “ปฏิทินเมือง” และมองไม่เห็นนัดอื่นของคุณ</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {h.google_connected && h.google_status === "ok" ? (
              <>
                <span className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-ai"><CalendarCheck aria-hidden size={18} /> เชื่อมแล้ว</span>
                <Button variant="secondary" onClick={sync} loading={syncing} className="min-h-11"><RefreshCw aria-hidden size={16} /> ซิงก์ตอนนี้</Button>
              </>
            ) : health?.google_enabled ? (
              <Button variant="dark" onClick={connectGoogle} loading={connecting} className="min-h-11">
                {h.google_status === "reconnect" ? "เชื่อม Google ใหม่อีกครั้ง" : "เชื่อม Google Calendar"}
              </Button>
            ) : (
              <p className="text-[0.85rem] text-ink-3">ตอนนี้ยังเชื่อม Google โดยตรงไม่ได้ ใช้ลิงก์ปฏิทินด้านล่างแทนได้</p>
            )}
          </div>
        </div>
        <div className="rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4">
          <p className="font-semibold">ลิงก์ปฏิทิน (Apple, Outlook, Google)</p>
          <p className="mt-0.5 text-[0.88rem] text-ink-2">กดเพิ่มครั้งเดียว แอปปฏิทินจะดึงข้อมูลใหม่เองเป็นรอบ อาจช้ากว่าหลายชั่วโมง ลิงก์นี้เป็นของบ้านนี้คนเดียว</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <a href={webcal} className="inline-flex min-h-11 items-center rounded-[var(--radius-control)] bg-ink px-4 font-semibold text-white hover:bg-ink-2">เพิ่มในแอปปฏิทิน</a>
            <Button variant="secondary" className="min-h-11" onClick={() => copy(webcal, "คัดลอกลิงก์ปฏิทินแล้ว")}><Copy aria-hidden size={16} /> คัดลอกลิงก์</Button>
            <a href={icsUrl(h, id, true)} className="inline-flex min-h-11 items-center gap-1.5 rounded-[var(--radius-control)] border border-rule-strong px-4 font-semibold hover:border-ink-3"><Download aria-hidden size={16} /> ดาวน์โหลด .ics</a>
          </div>
        </div>
      </div>

      <SectionTitle aside={<Link href={`/households/${id}/edit`} className="inline-flex min-h-11 items-center gap-1 text-[0.9rem] font-semibold text-ink-2 hover:text-ink"><Pencil aria-hidden size={15} /> แก้ไข</Link>}>
        ข้อมูลที่ใช้คิดแผน
      </SectionTitle>
      <dl className="grid grid-cols-[7.5rem_1fr] gap-x-4 gap-y-2 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4 text-[0.92rem]">
        <dt className="text-ink-3">คนในบ้าน</dt>
        <dd>ผู้ใหญ่ {h.members.adults} · ผู้สูงอายุ {h.members.elderly} · เด็ก {h.members.children} · ทารก {h.members.infants}</dd>
        <dt className="text-ink-3">ต้องระวัง</dt>
        <dd>{needs.length ? needs.map((n) => labels[n] ?? n).join(" · ") : "—"}</dd>
        <dt className="text-ink-3">ทำงาน</dt>
        <dd>{WORK_TH[h.work_pattern]}</dd>
        <dt className="text-ink-3">เดินทาง</dt>
        <dd>{h.commute_modes.map((m) => COMMUTE_TH[m]).join(", ") || "—"}{h.commute_roads.length ? ` · ผ่าน ${h.commute_roads.join(", ")}` : ""}</dd>
        <dt className="text-ink-3">เตือนคืนก่อน</dt>
        <dd className="num text-[1.05rem] font-bold">{h.reminder_time}</dd>
        {h.ai_notes.length > 0 && <><dt className="text-ink-3">AI จดไว้</dt><dd>{h.ai_notes.join(" · ")}</dd></>}
      </dl>

      {myHouseholds.token(id) && (
        <div className="mt-6 rounded-[var(--radius-sheet)] border border-gold/40 bg-gold-wash p-4">
          <p className="flex items-center gap-1.5 font-semibold"><KeyRound aria-hidden size={17} /> เปิดบ้านนี้บนเครื่องอื่น</p>
          <p className="mt-0.5 text-[0.88rem] text-ink-2">ลิงก์นี้คือกุญแจของบ้าน ใครมีลิงก์จะเห็นและแก้ข้อมูลบ้านนี้ได้ ส่งให้คนในบ้านเท่านั้น</p>
          <Button variant="secondary" className="mt-3 min-h-11" onClick={() => copy(openLink(id, myHouseholds.token(id)!), "คัดลอกลิงก์บ้านแล้ว เก็บไว้ในที่ปลอดภัย")}>
            <Copy aria-hidden size={16} /> คัดลอกลิงก์บ้าน
          </Button>
        </div>
      )}

      <LineGroupBox hid={id} />

      <div className="mt-8 flex justify-center">
        <Button variant="danger" onClick={remove} loading={removing}><Trash2 aria-hidden size={16} /> ลบบ้านนี้</Button>
      </div>
    </div>
  );
}

export default function HouseholdPage() {
  return <Suspense fallback={<p className="text-ink-3">กำลังโหลด…</p>}><HouseholdDetail /></Suspense>;
}
