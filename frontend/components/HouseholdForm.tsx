"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Check, ChevronDown, MapPin, ScanText, ShieldCheck, User, X } from "lucide-react";
import { api, type HouseholdInput, type Reference } from "@/lib/api";
import { COMMUTE_TH, HOUSING_TH, WORK_TH } from "@/lib/thai";
import { LocationPicker } from "./LocationPicker";
import { Button, Chip, Field, inputClass, Notice as Callout } from "./ui";

/** Inline validation message under the field it belongs to. Icon + text, never colour alone. */
function FieldError({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <p id={id} role="alert" className="flex items-start gap-1.5 text-[0.9rem] font-semibold text-red-deep">
      <AlertCircle aria-hidden size={17} className="mt-[0.2rem] shrink-0" /> {children}
    </p>
  );
}

const MEMBER_GROUPS: { key: "infants" | "children" | "elderly"; title: string; sub: string; icon: number; need?: string; tags: string[] }[] = [
  { key: "infants", title: "ทารก", sub: "ต่ำกว่า 1 ขวบ", icon: 16, need: "infant", tags: ["asthma_allergy"] },
  { key: "children", title: "เด็ก", sub: "1–15 ปี", icon: 20, tags: ["toddler", "school_kid", "asthma_allergy"] },
  { key: "elderly", title: "ผู้สูงอายุ", sub: "60 ปีขึ้นไป", icon: 26, need: "elderly", tags: ["bedridden", "wheelchair", "chronic_illness", "heart_lung"] },
];
const MEDICAL = ["oxygen_concentrator", "cpap", "home_dialysis", "air_mattress", "insulin_fridge", "nebulizer"];
const MEDICAL_HINT = ["bedridden", "chronic_illness", "heart_lung", ...MEDICAL];
const EXTRAS = ["pets", "aquarium", "wfh_internet", "online_seller", "food_shop_freezer", "night_shift_sleeper", "water_pump_dependent", "high_floor_elevator", "ev_charging"];
const AWAY = ["office", "hybrid", "student"];
const ROAD_MODES = ["car", "motorcycle", "bus", "taxi"];
const STEP_COPY = [
  ["บ้านอยู่ที่ไหน", "ใช้เทียบกับพื้นที่ในประกาศ เก็บแค่พิกัด ไม่เก็บบ้านเลขที่"],
  ["ใครอยู่บ้านนี้บ้าง", "แตะ + แล้วจะมีคำถามเฉพาะกลุ่มขึ้นมา"],
  ["ชีวิตประจำวัน", "ใช้บอกว่าตอนเกิดเหตุคุณอยู่บ้านไหม และเตือนเฉพาะเส้นทางที่ใช้"],
  ["เล่าเพิ่มเติม", "ไม่บังคับ พิมพ์อะไรก็ได้ที่อยากให้ระบบรู้เกี่ยวกับบ้านนี้"],
  ["รับการแจ้งเตือน", "เลือกเวลาที่จะเตือนคืนก่อนวันเกิดเหตุ"],
];

type Live = { tone: "urgent" | "important" | "quiet" | "info"; tag: string; text: string };
const TONE: Record<Live["tone"], string> = { urgent: "bg-red text-white", important: "bg-gold text-ink", quiet: "bg-white/25 text-white", info: "bg-white/12 text-white/85" };

function LivePanel({ items }: { items: Live[] }) {
  return (
    <div className="rounded-[var(--radius-sheet)] bg-ink px-4 py-3 text-white" aria-live="polite">
      <p className="mb-2 flex justify-between text-[0.72rem] font-semibold tracking-wide text-white/60"><span>บ้านนี้จะได้รับเตือนแบบนี้</span><span>อัปเดตทันที</span></p>
      <ul className="grid gap-2">
        {items.map((x, i) => (
          <li key={i} className="flex animate-drop gap-2 text-[0.88rem] leading-snug">
            <span className={`mt-px h-fit shrink-0 rounded-full px-2 py-0.5 text-[0.75rem] font-bold ${TONE[x.tone]}`}>{x.tag}</span>
            <span>{x.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Collapse({ open, children }: { open: boolean; children: React.ReactNode }) {
  return (
    <div className={`grid transition-[grid-template-rows,opacity] duration-300 ${open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"}`} aria-hidden={!open} inert={!open}>
      <div className="min-h-0 overflow-hidden">{children}</div>
    </div>
  );
}

function MiniStepper({ value, onChange, min, label }: { value: number; onChange: (v: number) => void; min: number; label: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <button type="button" aria-label={`ลด${label}`} disabled={value <= min} onClick={() => onChange(Math.max(min, value - 1))}
        className="grid size-11 place-items-center rounded-full border border-rule-strong text-xl text-ink-2 hover:border-ink-3 disabled:opacity-30">−</button>
      <span className="num w-7 text-center text-[1.35rem] font-bold" aria-live="polite">{value}</span>
      <button type="button" aria-label={`เพิ่ม${label}`} onClick={() => onChange(Math.min(20, value + 1))}
        className="grid size-11 place-items-center rounded-full border border-red text-xl text-red hover:bg-red-wash">+</button>
    </div>
  );
}

function MemberRow({ icon, title, sub, children }: { icon: number; title: string; sub: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-red-wash"><User aria-hidden size={icon} className="text-red" /></span>
      <span className="min-w-0 flex-1"><span className="block font-semibold">{title}</span><span className="block text-[0.8rem] text-ink-3">{sub}</span></span>
      {children}
    </div>
  );
}

function liveForMembers(v: HouseholdInput, labels: Record<string, string>): Live[] {
  const n = new Set([...v.needs, ...v.ai_needs]);
  const L: Live[] = [];
  const power = ["bedridden", ...MEDICAL].filter((x) => n.has(x));
  if (power.length) L.push({ tone: "urgent", tag: "ด่วน", text: `ไฟดับที่โดนบ้านนี้ → เตือนด่วน แผนเริ่มจาก${power.map((x) => labels[x] ?? x).join(" ")}` });
  if (n.has("high_floor_elevator") || n.has("wheelchair")) L.push({ tone: "important", tag: "สำคัญ", text: "ไฟดับ → ลิฟต์ใช้ไม่ได้ แผนจะให้วางแผนขึ้นลงก่อน" });
  const water = ["infant", "home_dialysis", "bedridden", "water_pump_dependent"].filter((x) => n.has(x));
  if (water.length) L.push({ tone: "important", tag: "สำคัญ", text: `น้ำไม่ไหล → บอกจำนวนลิตรที่ต้องสำรอง สำหรับ${water.map((x) => labels[x] ?? x).join(" ")}` });
  const air = ["asthma_allergy", "heart_lung", "infant", "pregnant"].filter((x) => n.has(x));
  if (air.length) L.push({ tone: "important", tag: "สำคัญ", text: "ฝุ่น PM2.5 ในเขตของบ้าน → ระดับเตือนสูงขึ้นหนึ่งขั้น" });
  if (n.has("wheelchair")) L.push({ tone: "important", tag: "สำคัญ", text: "ปิดถนนบนเส้นทางประจำ → นับเป็นเรื่องสำคัญของผู้ใช้วีลแชร์" });
  const misc = ["pets", "aquarium", "online_seller", "food_shop_freezer", "wfh_internet", "ev_charging"].filter((x) => n.has(x));
  if (misc.length) L.push({ tone: "info", tag: "ในแผน", text: `ไฟดับ → แผนจะรวมเรื่อง${misc.map((x) => labels[x] ?? x).join(" ")}` });
  L.push({ tone: "quiet", tag: "เงียบ", text: "ประกาศที่ไม่โดนบ้านนี้ → ไม่ส่งอะไรเข้าปฏิทินเลย" });
  return L;
}

function liveForRoutine(v: HouseholdInput): Live[] {
  const L: Live[] = [];
  const days = v.work_days.map((d) => DAYS[d]).join(" ");
  if (AWAY.includes(v.work_pattern)) {
    L.push({ tone: "info", tag: `${v.leave_time}–${v.return_time}`, text: `ถ้าเหตุเกิดตอนออกจากบ้าน${days ? ` (วัน ${days})` : ""} → แผนจะให้เตรียมก่อนออกจากบ้าน และฝากคนที่อยู่บ้าน` });
  } else if (v.work_pattern === "shift_night") {
    L.push({ tone: "info", tag: "นอนกลางวัน", text: `เหตุตรงเวลานอน ${v.sleep_start ?? "08:00"}–${v.sleep_end ?? "15:00"} → เตือนให้เตรียมก่อนนอน` });
  } else if (v.work_pattern === "shop_at_home") {
    L.push({ tone: "info", tag: "ร้าน", text: "ไฟดับหรือน้ำไม่ไหลช่วงเปิดร้าน → แผนจะให้เตรียมก่อนเปิดร้าน" });
  } else {
    L.push({ tone: "info", tag: "อยู่บ้าน", text: "อยู่บ้านช่วงกลางวัน → แผนจะเน้นสิ่งที่ต้องทำระหว่างเกิดเหตุ" });
  }
  if (v.commute_roads.length) {
    L.push({ tone: "important", tag: "ถนน", text: `ปิดถนน${v.commute_roads.join(", ")} → เตือนเฉพาะวันที่เดินทาง ถ้าตรงช่วงเดินทางนับเป็นกระทบสูง` });
  } else if (v.commute_modes.some((m) => ROAD_MODES.includes(m))) {
    L.push({ tone: "info", tag: "ถนน", text: "เพิ่มถนนที่ผ่านประจำ เพื่อรับเตือนเมื่อมีประกาศปิดถนน" });
  }
  return L;
}

const COMMON_ROADS = ["สุขุมวิท", "พระราม 4", "พระราม 9", "เพชรบุรีตัดใหม่", "ลาดพร้าว", "รัชดาภิเษก", "พหลโยธิน", "วิภาวดีรังสิต", "บางนา-ตราด", "สาทร", "สีลม", "งามวงศ์วาน", "รามคำแหง", "ศรีนครินทร์", "จรัญสนิทวงศ์", "เพชรเกษม"];

const STEPS = ["ที่อยู่", "คนในบ้าน", "ชีวิตประจำวัน", "เล่าเพิ่ม", "การแจ้งเตือน"];

export const EMPTY_HOUSEHOLD: HouseholdInput = {
  name: "", lat: 0, lng: 0, district: "", road: "", soi_number: null, housing: "house", floor: null,
  has_water_tank: false, has_water_pump: false, members: { adults: 1, elderly: 0, children: 0, infants: 0 },
  needs: [], work_pattern: "office", commute_modes: [], commute_roads: [], leave_time: "07:30", return_time: "18:30",
  reminder_time: "20:00", notes: "", ai_needs: [], ai_notes: [],
  morning_reminder_time: "07:00", quiet_start: "22:00", quiet_end: "06:00", elder_call_name: "",
  work_days: [0, 1, 2, 3, 4], work_start: null, work_end: null, sleep_start: null, sleep_end: null,
  backup_power: false, backup_oxygen: false, water_tank_litres: null, building_generator: "unknown", elderly_alone_daytime: false,
};

const DAYS = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."];
const POWER_CRITICAL = ["oxygen_concentrator", "cpap", "home_dialysis", "air_mattress", "insulin_fridge", "nebulizer", "wfh_internet", "online_seller", "food_shop_freezer"];

function DayPicker({ value, onChange, label }: { value: number[]; onChange: (v: number[]) => void; label: string }) {
  return (
    <fieldset>
      <legend className="mb-2 text-[0.92rem] font-semibold">{label}</legend>
      <div className="grid grid-cols-7 gap-1.5">
        {DAYS.map((d, i) => (
          <button key={d} type="button" aria-pressed={value.includes(i)} onClick={() => onChange(value.includes(i) ? value.filter((x) => x !== i) : [...value, i].sort())}
            className={`min-h-11 rounded-[var(--radius-control)] border text-[0.9rem] font-semibold transition-colors ${value.includes(i) ? "border-ink bg-ink text-white" : "border-rule-strong bg-sheet text-ink-2 hover:border-ink-3"}`}>
            {d}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function TimePair({ a, b, la, lb, onA, onB, idA, idB }: { a: string; b: string; la: string; lb: string; onA: (v: string) => void; onB: (v: string) => void; idA: string; idB: string }) {
  return (
    <div className="grid grid-cols-2 gap-3">
      <Field label={la} htmlFor={idA}><input id={idA} type="time" className={`${inputClass} num text-[1.15rem]`} value={a} onChange={(e) => onA(e.target.value)} /></Field>
      <Field label={lb} htmlFor={idB}><input id={idB} type="time" className={`${inputClass} num text-[1.15rem]`} value={b} onChange={(e) => onB(e.target.value)} /></Field>
    </div>
  );
}

function toggle<T>(list: T[], v: T): T[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export function HouseholdForm({ initial, onSubmit, submitLabel }: { initial: HouseholdInput; onSubmit: (v: HouseholdInput) => Promise<void>; submitLabel: string }) {
  const [v, setV] = useState<HouseholdInput>(initial);
  const [step, setStep] = useState(0);
  const [ref, setRef] = useState<Reference | null>(null);
  const [reading, setReading] = useState(false);
  const [aiResult, setAiResult] = useState<{ needs: string[]; extra_notes: string[]; evidence: string[] } | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);
  const [roadDraft, setRoadDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { api.reference().then(setRef).catch(() => setError("โหลดตัวเลือกไม่สำเร็จ ลองรีเฟรช")); }, []);

  const set = <K extends keyof HouseholdInput>(k: K, val: HouseholdInput[K]) => setV((p) => ({ ...p, [k]: val }));
  const labels = ref?.needs ?? {};
  const hasPin = v.lat !== 0 && v.lng !== 0;

  const [picking, setPicking] = useState(false);
  const [medicalOpen, setMedicalOpen] = useState<boolean | null>(null);
  const [extrasOpen, setExtrasOpen] = useState<boolean | null>(null);
  const showMedical = medicalOpen ?? v.needs.some((n) => MEDICAL_HINT.includes(n));
  const showExtras = extrasOpen ?? v.needs.some((n) => EXTRAS.includes(n));

  function setMembers(key: "infants" | "children" | "elderly", count: number, need?: string) {
    setV((p) => {
      const needs = need ? (count > 0 ? [...new Set([...p.needs, need])] : p.needs.filter((x) => x !== need)) : p.needs;
      return { ...p, members: { ...p.members, [key]: count }, needs };
    });
  }

  function addRoad(raw: string) {
    const r = raw.trim();
    if (r && !v.commute_roads.includes(r)) set("commute_roads", [...v.commute_roads, r]);
    setRoadDraft("");
  }

  async function readNotes() {
    setReading(true); setAiError(null);
    try {
      const r = await api.understand(v.notes);
      setAiResult(r);
      setV((p) => ({ ...p, ai_needs: r.needs.filter((n) => !p.needs.includes(n)), ai_notes: r.extra_notes }));
    } catch (e) {
      setAiError(e instanceof Error ? e.message : "อ่านไม่สำเร็จ");
    } finally { setReading(false); }
  }

  // Step 0 problems, in the order the fields appear. The message renders under its own field.
  function validate(s: number): { field: "pin" | "name" | "district"; msg: string } | null {
    if (s === 0) {
      if (!hasPin) return { field: "pin", msg: "เลือกตำแหน่งบ้านบนแผนที่ก่อน" };
      if (!v.name.trim()) return { field: "name", msg: "ตั้งชื่อเรียกบ้านก่อน เช่น บ้านลาดพร้าว" };
      if (!v.district) return { field: "district", msg: "เลือกเขตของบ้าน" };
    }
    return null;
  }
  // Once the user has tried to move on, step-0 errors stay live and clear themselves as fields are fixed.
  const [attempted, setAttempted] = useState(false);
  const invalid = attempted && step === 0 ? validate(0) : null;

  function showProblem(field: string) {
    setStep(0);
    setAttempted(true);
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    requestAnimationFrame(() => {
      const el = document.getElementById(field);
      el?.scrollIntoView({ block: "center", behavior: smooth ? "smooth" : "auto" });
      el?.focus({ preventScroll: true });
    });
  }

  function next() {
    const problem = validate(step);
    setError(null);
    if (problem) return showProblem(problem.field);
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function goTo(i: number) {
    if (i <= step) { setStep(i); return; }
    const problem = validate(0);
    if (problem) return showProblem(problem.field);
    setStep(i);
  }

  async function save() {
    if (saving) return;
    const problem = validate(0);
    if (problem) return showProblem(problem.field);
    setSaving(true); setError(null);
    try {
      await onSubmit({ ...v, road: v.road?.trim() || null, name: v.name.trim() });
    } catch (e) {
      setError(e instanceof Error ? e.message : "บันทึกไม่สำเร็จ");
      setSaving(false);
    }
  }

  const isCondo = v.housing === "condo_low" || v.housing === "condo_high";

  return (
    <div>
      <ol className="mb-5 grid grid-cols-5 gap-1.5" aria-label="ขั้นตอน">
        {STEPS.map((s, i) => (
          <li key={s}>
            <button type="button" onClick={() => goTo(i)} className="min-h-11 w-full text-left" aria-current={i === step ? "step" : undefined}>
              <span className={`block h-1.5 rounded-full ${i <= step ? "bg-red" : "bg-rule"}`} />
              <span className={`mt-1.5 block text-[0.75rem] font-semibold leading-tight ${i === step ? "text-ink" : "text-ink-3"}`}>{s}</span>
            </button>
          </li>
        ))}
      </ol>
      <h2 className="text-[1.3rem] font-bold leading-tight tracking-tight">{STEP_COPY[step][0]}</h2>
      <p className="mb-5 mt-0.5 text-[0.9rem] text-ink-3">{STEP_COPY[step][1]}</p>

      {step === 0 && (
        <div className="grid gap-5">
          <div className="grid gap-2">
            <span className="text-[0.92rem] font-semibold">ตำแหน่งบ้าน</span>
            {hasPin ? (
              <button id="pin" type="button" onClick={() => setPicking(true)} className="flex items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-3 text-left hover:border-ink-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-full bg-red-wash"><MapPin aria-hidden size={20} className="text-red" /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{v.road ? `${v.soi_number ? `ซอย${v.road} ${v.soi_number}` : `ถนน${v.road}`}` : "ปักหมุดแล้ว"}</span>
                  <span className="block text-[0.82rem] text-ink-3">{v.district ? `เขต${v.district} · ` : ""}<span className="num">{v.lat.toFixed(5)}, {v.lng.toFixed(5)}</span></span>
                </span>
                <span className="text-[0.85rem] font-semibold text-red">แก้</span>
              </button>
            ) : (
              <Button id="pin" type="button" onClick={() => setPicking(true)} className="w-full"
                aria-invalid={invalid?.field === "pin" || undefined} aria-describedby={invalid?.field === "pin" ? "pin-error" : undefined}>
                <MapPin aria-hidden size={18} /> เลือกตำแหน่งบนแผนที่
              </Button>
            )}
            {invalid?.field === "pin" && <FieldError id="pin-error">{invalid.msg}</FieldError>}
            <p className="text-[0.8rem] text-ink-3">ค้นหา ใช้ตำแหน่งปัจจุบัน หรือเลื่อนแผนที่ ระบบเติมถนน ซอย เขตให้ · เก็บแค่พิกัด ไม่เก็บบ้านเลขที่</p>
          </div>
          <Field label="ชื่อเรียกบ้านนี้" htmlFor="name">
            <input id="name" className={inputClass} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="เช่น บ้านลาดพร้าว, คอนโดแม่" maxLength={60}
              aria-invalid={invalid?.field === "name" || undefined} aria-describedby={invalid?.field === "name" ? "name-error" : undefined} />
            {invalid?.field === "name" && <FieldError id="name-error">{invalid.msg}</FieldError>}
            <div className="flex flex-wrap gap-2">
              {["บ้าน", "คอนโด", "บ้านพ่อแม่", "บ้านญาติ"].map((n) => <Chip key={n} selected={v.name === n} onClick={() => set("name", n)}>{n}</Chip>)}
            </div>
          </Field>
          <div className="grid grid-cols-[1fr_7rem] gap-3">
            <Field label="ถนน" htmlFor="road">
              <input id="road" list="roads" className={inputClass} value={v.road ?? ""} onChange={(e) => set("road", e.target.value)} placeholder="เช่น ลาดพร้าว" />
              <datalist id="roads">{COMMON_ROADS.map((r) => <option key={r} value={r} />)}</datalist>
            </Field>
            <Field label="ซอยที่" htmlFor="soi">
              <input id="soi" inputMode="numeric" className={`${inputClass} num text-[1.2rem]`} value={v.soi_number ?? ""} onChange={(e) => set("soi_number", e.target.value ? parseInt(e.target.value.replace(/\D/g, "")) || null : null)} placeholder="เช่น 112" />
            </Field>
          </div>
          <p className="-mt-3 text-[0.82rem] text-ink-3">ใช้เทียบกับประกาศที่บอกช่วงซอย เช่น “ซอย 101 ถึง 130 ฝั่งเลขคี่” ถ้าบ้านไม่อยู่ในซอยเลข เว้นว่างได้</p>
          <Field label="เขต" htmlFor="district">
            <select id="district" className={inputClass} value={v.district} onChange={(e) => set("district", e.target.value)}
              aria-invalid={invalid?.field === "district" || undefined} aria-describedby={invalid?.field === "district" ? "district-error" : undefined}>
              <option value="">เลือกเขต</option>
              {ref?.districts.map((d) => <option key={d} value={d}>เขต{d}</option>)}
            </select>
            {invalid?.field === "district" && <FieldError id="district-error">{invalid.msg}</FieldError>}
          </Field>
          <Field label="ลักษณะที่พัก">
            <div className="flex flex-wrap gap-2">
              {(ref?.housing ?? Object.keys(HOUSING_TH)).map((k) => <Chip key={k} selected={v.housing === k} onClick={() => set("housing", k)}>{HOUSING_TH[k]}</Chip>)}
            </div>
          </Field>
          {isCondo && (
            <Field label="อยู่ชั้นที่" htmlFor="floor">
              <input id="floor" inputMode="numeric" className={`${inputClass} num w-28 text-[1.2rem]`} value={v.floor ?? ""} onChange={(e) => set("floor", e.target.value ? parseInt(e.target.value.replace(/\D/g, "")) || null : null)} />
            </Field>
          )}
          {isCondo && (
            <Field label="อาคารมีเครื่องปั่นไฟสำรองสำหรับลิฟต์และปั๊มน้ำไหม">
              <div className="flex flex-wrap gap-2">
                {([["yes", "มี"], ["no", "ไม่มี"], ["unknown", "ไม่แน่ใจ"]] as const).map(([k, l]) => (
                  <Chip key={k} selected={v.building_generator === k} onClick={() => set("building_generator", k)}>{l}</Chip>
                ))}
              </div>
            </Field>
          )}
          <div className="flex flex-wrap gap-2">
            <Chip selected={v.has_water_tank} onClick={() => set("has_water_tank", !v.has_water_tank)}>มีถังเก็บน้ำ</Chip>
            <Chip selected={v.has_water_pump} onClick={() => set("has_water_pump", !v.has_water_pump)}>ใช้ปั๊มน้ำ (ไฟดับ = น้ำไม่ไหล)</Chip>
          </div>
          {v.has_water_tank && (
            <Field label="ถังเก็บน้ำจุประมาณกี่ลิตร (ไม่บังคับ)" hint="ถ้าพอใช้ ระบบจะไม่บอกให้รองน้ำเพิ่ม" htmlFor="tank">
              <div className="flex flex-wrap items-center gap-2">
                {[500, 1000, 2000].map((l) => <Chip key={l} selected={v.water_tank_litres === l} onClick={() => set("water_tank_litres", v.water_tank_litres === l ? null : l)}><span className="num">{l.toLocaleString()}</span> ลิตร</Chip>)}
                <input id="tank" inputMode="numeric" placeholder="อื่น ๆ" className={`${inputClass} num w-28`} value={v.water_tank_litres && ![500, 1000, 2000].includes(v.water_tank_litres) ? v.water_tank_litres : ""}
                  onChange={(e) => set("water_tank_litres", e.target.value ? parseInt(e.target.value.replace(/\D/g, "")) || null : null)} />
              </div>
            </Field>
          )}
        </div>
      )}

      {step === 1 && (
        <div className="grid gap-3">
          <div className="overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            <MemberRow icon={26} title="ผู้ใหญ่" sub="15–59 ปี">
              <MiniStepper label="ผู้ใหญ่" min={1} value={v.members.adults} onChange={(x) => set("members", { ...v.members, adults: x })} />
            </MemberRow>
          </div>
          {MEMBER_GROUPS.map((g) => {
            const count = v.members[g.key];
            return (
              <div key={g.key} className="overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
                <MemberRow icon={g.icon} title={g.title} sub={g.sub}>
                  <MiniStepper label={g.title} min={0} value={count} onChange={(x) => setMembers(g.key, x, g.need)} />
                </MemberRow>
                <Collapse open={count > 0}>
                  <div className="border-t border-rule bg-paper-2/60 px-4 pb-4 pt-3">
                    <p className="mb-2 text-[0.82rem] text-ink-3">มีข้อใดตรงกับ{g.title}ในบ้านบ้าง</p>
                    <div className="flex flex-wrap gap-2">
                      {g.tags.map((t) => <Chip key={t} selected={v.needs.includes(t)} onClick={() => set("needs", toggle(v.needs, t))}>{labels[t] ?? t}</Chip>)}
                    </div>
                  </div>
                </Collapse>
              </div>
            );
          })}
          <div className="overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            <MemberRow icon={26} title="มีผู้ตั้งครรภ์" sub="เตือนเรื่องฝุ่นและน้ำเป็นพิเศษ">
              <Chip selected={v.needs.includes("pregnant")} onClick={() => set("needs", toggle(v.needs, "pregnant"))}>{v.needs.includes("pregnant") ? "มี" : "ไม่มี"}</Chip>
            </MemberRow>
          </div>

          <div className="overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            <button type="button" aria-expanded={showMedical} onClick={() => setMedicalOpen(!showMedical)} className="flex min-h-12 w-full items-center justify-between gap-2 px-4 py-3 text-left">
              <span><span className="block font-semibold">ใช้อุปกรณ์การแพทย์ที่ต้องมีไฟหรือน้ำไหม</span><span className="block text-[0.8rem] text-ink-3">ไฟดับที่โดนบ้านนี้จะเตือนแบบด่วน (ไม่บังคับ)</span></span>
              <ChevronDown aria-hidden size={18} className={`shrink-0 text-ink-3 transition-transform ${showMedical ? "rotate-180" : ""}`} />
            </button>
            <Collapse open={showMedical}>
              <div className="border-t border-rule px-4 pb-4 pt-3">
                <div className="flex flex-wrap gap-2">
                  {MEDICAL.map((t) => <Chip key={t} selected={v.needs.includes(t)} onClick={() => set("needs", toggle(v.needs, t))}>{labels[t] ?? t}</Chip>)}
                </div>
                <p className="mt-3 flex gap-2 rounded-lg border border-gold/40 bg-gold-wash px-3 py-2 text-[0.8rem] leading-snug text-ink-2">
                  <ShieldCheck aria-hidden size={16} className="mt-0.5 shrink-0 text-tool" />
                  ข้อมูลสุขภาพเก็บเฉพาะที่เลือก ไม่เก็บชื่อหรือเบอร์โทร และลบบ้านได้ทุกเมื่อ
                </p>
              </div>
            </Collapse>
          </div>

          <div className="overflow-hidden rounded-[var(--radius-sheet)] border border-rule bg-sheet">
            <button type="button" aria-expanded={showExtras} onClick={() => setExtrasOpen(!showExtras)} className="flex min-h-12 w-full items-center justify-between gap-2 px-4 py-3 text-left font-semibold">
              ที่บ้านมีอย่างอื่นอีกไหม
              <ChevronDown aria-hidden size={18} className={`shrink-0 text-ink-3 transition-transform ${showExtras ? "rotate-180" : ""}`} />
            </button>
            <Collapse open={showExtras}>
              <div className="flex flex-wrap gap-2 border-t border-rule px-4 pb-4 pt-3">
                {EXTRAS.map((t) => <Chip key={t} selected={v.needs.includes(t)} onClick={() => set("needs", toggle(v.needs, t))}>{labels[t] ?? t}</Chip>)}
              </div>
            </Collapse>
          </div>

          {(v.needs.some((n) => POWER_CRITICAL.includes(n)) || v.needs.includes("bedridden") || v.members.elderly > 0) && (
            <div className="grid gap-3 rounded-[var(--radius-sheet)] border border-rule bg-paper-2 p-4">
              <p className="text-[0.92rem] font-semibold">ถามเพิ่มอีกนิด ช่วยให้แผนตรงขึ้น</p>
              <div className="flex flex-wrap gap-2">
                {v.needs.some((n) => POWER_CRITICAL.includes(n)) && (
                  <Chip selected={v.backup_power} onClick={() => set("backup_power", !v.backup_power)}>มีไฟสำรอง (พาวเวอร์แบงก์ / UPS / เครื่องปั่นไฟ)</Chip>
                )}
                {v.needs.includes("oxygen_concentrator") && (
                  <Chip selected={v.backup_oxygen} onClick={() => set("backup_oxygen", !v.backup_oxygen)}>มีถังออกซิเจนสำรอง</Chip>
                )}
                {(v.needs.includes("bedridden") || v.members.elderly > 0) && (
                  <Chip selected={v.elderly_alone_daytime} onClick={() => set("elderly_alone_daytime", !v.elderly_alone_daytime)}>ผู้สูงอายุอยู่บ้านคนเดียวช่วงกลางวัน</Chip>
                )}
              </div>
            </div>
          )}

          <LivePanel items={liveForMembers(v, labels)} />
        </div>
      )}

      {step === 2 && (
        <div className="grid gap-6">
          <fieldset>
            <legend className="mb-2 text-[0.92rem] font-semibold">ปกติทำอะไรตอนกลางวัน</legend>
            <div className="grid grid-cols-2 gap-2">
              {(ref?.work_patterns ?? Object.keys(WORK_TH)).map((k) => (
                <button key={k} type="button" aria-pressed={v.work_pattern === k} onClick={() => setV((p) => ({
                  ...p, work_pattern: k,
                  work_days: k === "hybrid" ? [] : k === "shift_night" || k === "shop_at_home" ? [0, 1, 2, 3, 4, 5, 6] : k === "office" || k === "student" ? [0, 1, 2, 3, 4] : [],
                }))}
                  className={`min-h-[52px] rounded-[var(--radius-sheet)] border px-3 text-[0.92rem] transition-colors ${v.work_pattern === k ? "border-ink bg-ink font-semibold text-white" : "border-rule-strong bg-sheet text-ink hover:border-ink-3"}`}>
                  {WORK_TH[k]}
                </button>
              ))}
            </div>
          </fieldset>
          <div>
            <Collapse open={AWAY.includes(v.work_pattern)}>
              <div className="grid gap-4">
                <DayPicker label={v.work_pattern === "hybrid" ? "เข้าออฟฟิศวันไหนบ้าง" : v.work_pattern === "student" ? "ไปเรียนวันไหนบ้าง" : "ออกจากบ้านวันไหนบ้าง"} value={v.work_days} onChange={(d) => set("work_days", d)} />
                <TimePair idA="leave" idB="ret" la="ออกจากบ้าน" lb="กลับถึงบ้าน" a={v.leave_time} b={v.return_time} onA={(x) => set("leave_time", x)} onB={(x) => set("return_time", x)} />
              </div>
            </Collapse>
            <Collapse open={v.work_pattern === "shift_night"}>
              <div className="grid gap-4">
                <DayPicker label="เข้ากะวันไหนบ้าง" value={v.work_days} onChange={(d) => set("work_days", d)} />
                <TimePair idA="ws" idB="we" la="เริ่มกะ" lb="เลิกกะ" a={v.work_start ?? "22:00"} b={v.work_end ?? "06:00"} onA={(x) => set("work_start", x)} onB={(x) => set("work_end", x)} />
                <TimePair idA="ss" idB="se" la="นอนกลางวันตั้งแต่" lb="ถึง" a={v.sleep_start ?? "08:00"} b={v.sleep_end ?? "15:00"} onA={(x) => set("sleep_start", x)} onB={(x) => set("sleep_end", x)} />
              </div>
            </Collapse>
            <Collapse open={v.work_pattern === "shop_at_home"}>
              <div className="grid gap-4">
                <DayPicker label="ร้านเปิดวันไหนบ้าง" value={v.work_days} onChange={(d) => set("work_days", d)} />
                <TimePair idA="os" idB="oe" la="เปิดร้าน" lb="ปิดร้าน" a={v.work_start ?? "07:00"} b={v.work_end ?? "19:00"} onA={(x) => set("work_start", x)} onB={(x) => set("work_end", x)} />
              </div>
            </Collapse>
          </div>
          <Field label="เดินทางด้วย" hint="เลือกได้หลายอย่าง">
            <div className="flex flex-wrap gap-2">
              {(ref?.commute_modes ?? Object.keys(COMMUTE_TH)).map((k) => <Chip key={k} selected={v.commute_modes.includes(k)} onClick={() => set("commute_modes", toggle(v.commute_modes, k))}>{COMMUTE_TH[k]}</Chip>)}
            </div>
          </Field>
          <Field label="ถนนที่ผ่านเป็นประจำ" hint="ใช้เตือนเมื่อมีประกาศปิดถนนบนเส้นทางของคุณ" htmlFor="roaddraft">
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); addRoad(roadDraft); }}>
              <input id="roaddraft" list="roads2" className={inputClass} value={roadDraft} onChange={(e) => setRoadDraft(e.target.value)} placeholder="พิมพ์ชื่อถนน" />
              <datalist id="roads2">{COMMON_ROADS.map((r) => <option key={r} value={r} />)}</datalist>
              <Button type="submit" variant="secondary" className="shrink-0">เพิ่ม</Button>
            </form>
            {v.commute_roads.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {v.commute_roads.map((r) => (
                  <span key={r} className="inline-flex min-h-11 items-center gap-1 rounded-full bg-ink pl-3.5 pr-1.5 text-[0.92rem] font-medium text-white">
                    {r}
                    <button type="button" aria-label={`ลบ ${r}`} onClick={() => set("commute_roads", v.commute_roads.filter((x) => x !== r))} className="grid size-7 place-items-center rounded-full hover:bg-white/15"><X aria-hidden size={14} /></button>
                  </span>
                ))}
              </div>
            )}
            <div className="flex flex-wrap gap-1.5">
              {COMMON_ROADS.filter((r) => !v.commute_roads.includes(r)).slice(0, 5).map((r) => (
                <button key={r} type="button" onClick={() => addRoad(r)} className="min-h-11 rounded-full border border-dashed border-rule-strong px-3 text-[0.82rem] text-ink-2 hover:border-ink-3 hover:text-ink">+ {r}</button>
              ))}
            </div>
          </Field>
          <LivePanel items={liveForRoutine(v)} />
        </div>
      )}

      {step === 3 && (
        <div className="grid gap-4">
          <div>
            <label htmlFor="notes" className="sr-only">เล่าเรื่องในบ้าน</label>
            <textarea id="notes" rows={5} maxLength={800} className={`${inputClass} py-3 leading-relaxed`} value={v.notes} onChange={(e) => set("notes", e.target.value)}
              placeholder="เช่น แม่อายุ 78 ใช้เครื่องผลิตออกซิเจน, เลี้ยงแมว 3 ตัว" />
            <p className="num mt-1 text-right text-[0.75rem] text-ink-3">{v.notes.length}/800</p>
          </div>
          <Button type="button" variant="secondary" onClick={readNotes} loading={reading} disabled={v.notes.trim().length < 3}>
            <ScanText aria-hidden size={18} /> ให้ AI อ่านเรื่องที่เล่า
          </Button>
          {aiError && <Callout tone="error">{aiError}</Callout>}
          {aiResult && (
            <div className="rounded-[var(--radius-sheet)] border border-ai/30 bg-ai-wash/50 p-4">
              <p className="font-semibold text-ai">AI เข้าใจว่าบ้านนี้มี</p>
              <p className="mb-3 text-[0.82rem] text-ink-3">AI เลือกจากรายการที่ระบบรู้จักเท่านั้น แตะเพื่อเอาออกหรือใส่กลับ</p>
              <div className="flex flex-wrap gap-2">
                {aiResult.needs.length === 0 && <span className="text-[0.9rem] text-ink-2">ไม่พบเรื่องที่ต้องระวังเพิ่ม</span>}
                {aiResult.needs.map((n) => (
                  v.needs.includes(n)
                    ? <span key={n} className="inline-flex min-h-11 items-center gap-1 rounded-full border border-rule-strong px-4 text-[0.9rem] text-ink-3"><Check aria-hidden size={14} /> {labels[n]} (เลือกไว้แล้ว)</span>
                    : <Chip key={n} tone="ai" selected={v.ai_needs.includes(n)} onClick={() => set("ai_needs", toggle(v.ai_needs, n))}>{labels[n] ?? n}</Chip>
                ))}
              </div>
              {aiResult.extra_notes.length > 0 && (
                <ul className="mt-3 list-disc space-y-0.5 pl-5 text-[0.9rem] text-ink-2">{aiResult.extra_notes.map((x, i) => <li key={i}>{x}</li>)}</ul>
              )}
              {aiResult.evidence.length > 0 && <p className="mt-3 text-[0.78rem] text-ink-3">อ้างอิงจากที่เล่า: {aiResult.evidence.map((e) => `“${e}”`).join(" ")}</p>}
            </div>
          )}
          <p className="rounded-[var(--radius-sheet)] bg-paper-2 px-4 py-3 text-[0.85rem] leading-relaxed text-ink-2">ข้อความนี้ใช้ปรับคำแนะนำให้ตรงกับบ้านคุณ ไม่แสดงให้ผู้อื่นเห็น</p>
        </div>
      )}

      {step === 4 && (
        <div className="grid gap-5">
          <fieldset>
            <legend className="mb-2 text-[0.92rem] font-semibold">เตือนคืนก่อนวันเกิดเหตุ เวลา</legend>
            <div className="grid grid-cols-4 gap-2">
              {["18:00", "19:00", "20:00", "21:00"].map((t) => (
                <button key={t} type="button" aria-pressed={v.reminder_time === t} onClick={() => set("reminder_time", t)}
                  className={`num min-h-12 rounded-full border text-[1.05rem] font-bold transition-colors ${v.reminder_time === t ? "border-ink bg-ink text-white" : "border-rule-strong bg-sheet text-ink hover:border-ink-3"}`}>{t}</button>
              ))}
            </div>
            <p className="mt-2 text-[0.82rem] text-ink-3">เลือกเวลาที่ว่างและยังไม่นอน เรื่องด่วนจะเตือนตามเวลาที่ต้องลงมือ</p>
          </fieldset>
          <fieldset className="grid gap-4 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4">
            <legend className="px-1 text-[0.92rem] font-semibold">แจ้งเตือนในกลุ่ม LINE ครอบครัว</legend>
            <Field label="ชื่อที่ใช้เรียกผู้สูงอายุในบ้าน" hint="ข้อความในกลุ่มจะขึ้นต้นด้วยชื่อนี้ เช่น “ถึงแม่” ถ้าเว้นว่างจะใช้ “ถึงทุกคนในบ้าน”" htmlFor="eldername">
              <input id="eldername" className={inputClass} maxLength={30} value={v.elder_call_name} onChange={(e) => set("elder_call_name", e.target.value)} placeholder="เช่น แม่, คุณยาย, พ่อ" />
            </Field>
            <Field label="เตือนสั้นอีกครั้งเช้าวันเกิดเหตุ เวลา" htmlFor="morning">
              <input id="morning" type="time" className={`${inputClass} num text-[1.15rem]`} value={v.morning_reminder_time} onChange={(e) => set("morning_reminder_time", e.target.value)} />
            </Field>
            <div>
              <p className="mb-2 text-[0.92rem] font-semibold">ช่วงห้ามรบกวน (ไม่ส่งข้อความในกลุ่ม)</p>
              <TimePair a={v.quiet_start} b={v.quiet_end} la="ตั้งแต่" lb="ถึง" idA="quietstart" idB="quietend"
                onA={(x) => set("quiet_start", x)} onB={(x) => set("quiet_end", x)} />
              <p className="mt-2 text-[0.82rem] text-ink-3">ข้อความที่ตรงช่วงนี้จะรอส่งตอนหมดช่วง ยกเว้นเหตุเริ่มก่อนนั้น ระบบจะส่งทันทีเพื่อให้ทันเตรียมตัว</p>
            </div>
          </fieldset>
          <Callout>หลังบันทึก เชื่อม Google Calendar หรือเพิ่มลิงก์ปฏิทิน (Apple Calendar และแอปอื่น) ได้ที่หน้าของบ้านนี้ นัดทุกอันเป็นสถานะ “ว่าง” ไม่บล็อกตารางประชุม</Callout>
        </div>
      )}

      {picking && (
        <LocationPicker initial={hasPin ? { lat: v.lat, lng: v.lng } : null} onClose={() => setPicking(false)}
          onConfirm={(p) => {
            setV((prev) => ({ ...prev, lat: p.lat, lng: p.lng, road: p.road ?? prev.road, soi_number: p.road ? p.soi_number : prev.soi_number, district: p.district ?? prev.district }));
            setPicking(false);
          }} />
      )}

      <div className="sticky z-20 -mx-4 mt-6 border-t border-rule bg-paper/95 px-4 pb-3 pt-3 backdrop-blur-sm bottom-[calc(60px+env(safe-area-inset-bottom))] md:bottom-0 md:pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
        {/* Save and load failures sit in the footer so they are on screen next to the button that caused them. */}
        {error && <div className="mb-3"><Callout tone="error">{error}</Callout></div>}
        <div className="flex gap-3">
          {step > 0 && <Button type="button" variant="secondary" className="w-28" onClick={() => { setStep(step - 1); window.scrollTo({ top: 0, behavior: "smooth" }); }}>ย้อนกลับ</Button>}
          {step < STEPS.length - 1 ? (
            <Button type="button" className="flex-1" onClick={next}>ถัดไป</Button>
          ) : (
            <Button type="button" className="flex-1" onClick={save} loading={saving}>{submitLabel}</Button>
          )}
        </div>
        {step < STEPS.length - 1 && step > 0 && (
          <button type="button" onClick={save} disabled={saving} className="mt-1 min-h-11 w-full text-center text-[0.85rem] font-semibold text-ink-2 underline disabled:opacity-55">บันทึกเลย ข้ามที่เหลือ</button>
        )}
      </div>
    </div>
  );
}
