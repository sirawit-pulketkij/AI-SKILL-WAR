"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { BellOff, RotateCcw } from "lucide-react";
import { api, type Notice } from "@/lib/api";
import { hhmm, shortDate } from "@/lib/thai";
import { MapView, type MapMarker } from "@/components/MapView";
import { PipelineTrace } from "@/components/PipelineTrace";
import { PlanSheet } from "@/components/PlanSheet";
import { CategoryBadge, LevelBadge, Notice as Callout, SectionTitle } from "@/components/ui";

// Map markers are SVG fill attributes, which cannot use var(); read the --lvl-* tokens at runtime instead.
// Fallbacks mirror globals.css for the server render; "none" has no token.
const LEVEL_FALLBACK: Record<string, string> = { high: "#d21f26", medium: "#9a5b00", low: "#556070", none: "#9b948c" };
function levelColor(lvl: string): string {
  if (lvl === "none" || typeof document === "undefined") return LEVEL_FALLBACK[lvl] ?? LEVEL_FALLBACK.none;
  return getComputedStyle(document.documentElement).getPropertyValue(`--lvl-${lvl}`).trim() || LEVEL_FALLBACK[lvl];
}
const FINAL = new Set(["done", "rejected", "failed"]);

export default function NoticePage() {
  const { id } = useParams<{ id: string }>();
  const [n, setN] = useState<Notice | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [needLabels, setNeedLabels] = useState<Record<string, string>>({});

  useEffect(() => { api.reference().then((r) => setNeedLabels(r.needs)).catch(() => {}); }, []);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const data = await api.notice(id);
        if (!alive) return;
        setN(data);
        setError(null);
        if (!FINAL.has(data.status)) timer = setTimeout(tick, 800);
      } catch (e) {
        if (!alive) return;
        setError(e instanceof Error ? e.message : "โหลดไม่สำเร็จ");
        timer = setTimeout(tick, 2500);
      }
    };
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);

  const s = n?.structured ?? null;
  const geometries = useMemo(() => (s?.geometries ?? []).map((g) => g.geojson).filter(Boolean) as GeoJSON.Geometry[], [s]);
  const markers: MapMarker[] = useMemo(() => {
    if (!n) return [];
    return Object.entries(n.households).map(([hid, h]) => {
      const imp = n.impacts.find((i) => i.household_id === hid);
      const lvl = imp?.level ?? "none";
      return { id: hid, lat: h.lat, lng: h.lng, label: h.name, color: levelColor(lvl), strong: lvl === "high" };
    });
  }, [n]);

  if (!n) {
    return error ? <Callout tone="error">{error}</Callout> : <p className="text-ink-3">กำลังเปิดประกาศ…</p>;
  }

  const finished = FINAL.has(n.status);
  const known = n.impacts.filter((i) => n.households[i.household_id]);  // households deleted since the match drop out
  const affected = known.filter((i) => i.level !== "none").sort((a, b) => ["high", "medium", "low"].indexOf(a.level) - ["high", "medium", "low"].indexOf(b.level));
  const quiet = known.filter((i) => i.level === "none");
  const w = s?.windows[0];

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        {s && <CategoryBadge category={s.category} />}
        {s?.agency && <span className="text-[0.85rem] text-ink-3">{s.agency}</span>}
      </div>
      <h1 className="mt-2 text-[1.6rem] font-bold leading-tight tracking-tight text-balance">
        {s?.title ?? (finished ? "ประกาศ" : "AI กำลังอ่านประกาศ…")}
      </h1>
      {w && (
        <p className="mt-1 text-[1rem] text-ink-2">
          {shortDate(w.start)} · {w.all_day ? "ทั้งวัน" : <span className="num text-[1.25rem] font-bold text-ink">{hhmm(w.start)}–{hhmm(w.end)}</span>}
          {s && s.windows.length > 1 && <span className="text-ink-3"> และอีก {s.windows.length - 1} ช่วง</span>}
        </p>
      )}

      {n.status === "rejected" && <div className="mt-5"><Callout title="ไม่ได้ส่งอะไรเข้าปฏิทิน">{n.message}</Callout></div>}
      {n.status === "failed" && (
        <div className="mt-5">
          <Callout tone="error" title={n.message ?? "ระบบอ่านประกาศนี้ไม่สำเร็จ"}>
            ประกาศต้นฉบับอยู่ด้านล่าง ลองวางใหม่อีกครั้งได้
          </Callout>
        </div>
      )}

      {(geometries.length > 0 || (finished && n.status === "done")) && (
        <div className="mt-5">
          <MapView geometries={geometries} markers={markers} height={260} />
          <p className="mt-1.5 text-[0.78rem] text-ink-3">เส้นแดง = พื้นที่ที่ AI อ่านจากประกาศ · จุด = บ้าน สีตามระดับผลกระทบ</p>
        </div>
      )}

      {finished && n.status === "done" && (
        <>
          <SectionTitle aside={<span className="text-[0.85rem] text-ink-3">{affected.length} จาก {known.length} บ้าน</span>}>บ้านที่ต้องเตรียมตัว</SectionTitle>
          {affected.length === 0 ? (
            <Callout>ประกาศนี้ไม่กระทบบ้านไหนเลย ปฏิทินทุกบ้านจึงเงียบ</Callout>
          ) : (
            <div className="grid gap-7">
              {affected.map((imp, i) => (
                <PlanSheet key={imp.household_id} hid={imp.household_id} household={n.households[imp.household_id]} impact={imp}
                  plan={n.plans.find((p) => p.household_id === imp.household_id)} notice={s!} needLabels={needLabels} delay={i * 120} />
              ))}
            </div>
          )}
          {quiet.length > 0 && (
            <>
              <SectionTitle>บ้านที่เงียบ</SectionTitle>
              <ul className="divide-y divide-rule rounded-[var(--radius-sheet)] border border-rule bg-sheet">
                {quiet.map((imp) => {
                  const h = n.households[imp.household_id];
                  return (
                    <li key={imp.household_id} className="flex items-start gap-3 px-4 py-3">
                      <BellOff aria-hidden size={18} className="mt-0.5 shrink-0 text-ink-3" />
                      <div className="min-w-0">
                        <p className="flex flex-wrap items-center gap-2 font-semibold">{h?.name}</p>
                        <p className="text-[0.85rem] text-ink-3">{imp.reasons[0]} · ไม่ส่งอะไรเข้าปฏิทิน</p>
                      </div>
                      <span className="ml-auto"><LevelBadge level="none" /></span>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </>
      )}

      <SectionTitle aside={!finished ? <span className="text-[0.85rem] font-medium text-red">สด</span> : undefined}>AI ทำอะไรไปบ้าง</SectionTitle>
      <PipelineTrace trace={n.trace} finished={finished} />

      <SectionTitle>ประกาศต้นฉบับ</SectionTitle>
      <div className="sheet px-5 pb-5 pt-6">
        <p className="whitespace-pre-line font-doc text-[1rem] leading-relaxed text-ink">{n.raw_text}</p>
        {n.source_url && <a href={n.source_url} target="_blank" rel="noreferrer" className="mt-3 block break-all text-[0.85rem] text-red underline">{n.source_url}</a>}
      </div>

      <div className="mt-8 flex justify-center">
        <Link href="/admin/notices/new" className="inline-flex min-h-12 items-center gap-2 rounded-[var(--radius-control)] border border-rule-strong px-5 font-semibold hover:border-ink-3">
          <RotateCcw aria-hidden size={18} /> วางประกาศอื่น
        </Link>
      </div>
    </div>
  );
}
