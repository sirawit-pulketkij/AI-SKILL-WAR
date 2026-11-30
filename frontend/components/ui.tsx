"use client";

import { Construction, Droplets, Loader2, Wind, Zap, FileText } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { CATEGORY_TH, LEVEL_TH } from "@/lib/thai";

type Variant = "primary" | "dark" | "secondary" | "ghost" | "danger";

export function Button({ variant = "primary", loading, children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  const styles: Record<Variant, string> = {
    primary: "bg-red text-white hover:bg-red-deep active:bg-red-deep shadow-[0_1px_0_rgb(0_0_0/0.15)]",
    dark: "bg-ink text-white hover:bg-ink-2 active:bg-ink-2",
    secondary: "bg-sheet text-ink border border-rule-strong hover:border-ink-3",
    ghost: "text-ink-2 hover:bg-paper-2",
    danger: "text-red border border-red/40 hover:bg-red-wash",
  };
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-[var(--radius-control)] px-5 text-[1rem] font-semibold transition-[background,border-color,transform] duration-150 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55 ${styles[variant]} ${className}`}
    >
      {loading && <Loader2 aria-hidden size={18} className="animate-spin" />}
      {children}
    </button>
  );
}

export function Chip({ selected, onClick, children, tone = "red" }: { selected: boolean; onClick: () => void; children: ReactNode; tone?: "red" | "ai" }) {
  const on = tone === "ai" ? "bg-ai text-white border-ai" : "bg-ink text-white border-ink";
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`min-h-11 rounded-full border px-4 py-2 text-[0.95rem] font-medium leading-snug transition-colors duration-150 ${selected ? on : "border-rule-strong bg-sheet text-ink-2 hover:border-ink-3 hover:text-ink"}`}
    >
      {children}
    </button>
  );
}

const CAT_ICON = { water: Droplets, power: Zap, road: Construction, pm25: Wind, other: FileText };

export function CategoryBadge({ category }: { category: string | null | undefined }) {
  const c = (category ?? "other") as keyof typeof CAT_ICON;
  const Icon = CAT_ICON[c] ?? FileText;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[0.8rem] font-semibold" style={{ color: `var(--cat-${c}, var(--ink-2))`, background: `var(--cat-${c}-wash, var(--paper-2))` }}>
      <Icon aria-hidden size={15} strokeWidth={2.2} />
      {CATEGORY_TH[c]}
    </span>
  );
}

export function LevelBadge({ level }: { level: string }) {
  if (level === "none") return <span className="whitespace-nowrap text-[0.8rem] font-medium text-ink-3">{LEVEL_TH.none}</span>;
  return (
    <span className="inline-flex items-center gap-1.5 text-[0.82rem] font-bold" style={{ color: `var(--lvl-${level})` }}>
      <span aria-hidden className="size-2.5 rounded-full" style={{ background: `var(--lvl-${level})` }} />
      {LEVEL_TH[level]}
    </span>
  );
}

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="grid gap-1.5">
      <label htmlFor={htmlFor} className="text-[0.92rem] font-semibold text-ink">{label}</label>
      {children}
      {hint && <p className="text-[0.82rem] text-ink-3">{hint}</p>}
    </div>
  );
}

export const inputClass =
  "min-h-12 w-full rounded-[var(--radius-control)] border border-rule-strong bg-sheet px-3.5 text-[1rem] text-ink placeholder:text-ink-3 focus:border-ink focus:outline-none aria-invalid:border-red aria-invalid:border-2";

export function Stepper({ value, onChange, min = 0, max = 20, label }: { value: number; onChange: (v: number) => void; min?: number; max?: number; label: string }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-rule py-2.5 last:border-0">
      <span className="text-[0.98rem]">{label}</span>
      <div className="flex items-center gap-1">
        <button type="button" aria-label={`ลด${label}`} onClick={() => onChange(Math.max(min, value - 1))} className="grid size-11 place-items-center rounded-full border border-rule-strong text-xl text-ink-2 hover:border-ink-3 disabled:opacity-40" disabled={value <= min}>−</button>
        <span className="num w-9 text-center text-[1.5rem] font-bold" aria-live="polite">{value}</span>
        <button type="button" aria-label={`เพิ่ม${label}`} onClick={() => onChange(Math.min(max, value + 1))} className="grid size-11 place-items-center rounded-full border border-rule-strong text-xl text-ink-2 hover:border-ink-3">+</button>
      </div>
    </div>
  );
}

export function Notice({ tone = "info", title, children }: { tone?: "info" | "error" | "ok"; title?: string; children: ReactNode }) {
  const t = { info: "bg-paper-2 text-ink-2", error: "bg-red-wash text-red-deep", ok: "bg-ai-wash text-ai" }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-[var(--radius-control)] px-4 py-3 text-[0.95rem] ${t}`}>
      {title && <p className="font-semibold">{title}</p>}
      <div>{children}</div>
    </div>
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 mt-9 flex items-end justify-between gap-3 first:mt-0">
      <h2 className="text-[1.2rem] font-bold tracking-tight text-balance">{children}</h2>
      {aside}
    </div>
  );
}
