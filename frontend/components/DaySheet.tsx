import type { ReactNode } from "react";
import { bkk, dayColor, TH_DAYS, TH_MONTHS } from "@/lib/thai";

/** One page of a Thai tear-off calendar: weekday colour strip, giant numeral, and whatever this day asks of you. */
export function DaySheet({ date, children, size = "lg", className = "", stacked = false, label, footer }: {
  date: string | Date; children?: ReactNode; size?: "lg" | "md"; className?: string; stacked?: boolean; label?: ReactNode; footer?: ReactNode;
}) {
  const d = bkk(date);
  const color = dayColor(d.weekday);
  const holidayRed = d.weekday === 0;
  const sheet = (
    <article className={`sheet overflow-hidden ${className}`} aria-label={`${TH_DAYS[d.weekday]} ${d.day} ${TH_MONTHS[d.month]} ${d.be}`}>
      <div className="h-[18px]" style={{ background: color }} />
      {size === "lg" ? (
        <div className="px-5 pb-5 pt-3">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[0.95rem] font-semibold" style={{ color: holidayRed ? "var(--red)" : "var(--ink-2)" }}>
                วัน{TH_DAYS[d.weekday]}
              </p>
              <p className="text-[0.85rem] text-ink-3">
                {TH_MONTHS[d.month]} <span className="num">{d.be}</span>
              </p>
            </div>
            {label}
          </div>
          <p className="num -mt-1 text-center text-[7.5rem] font-extrabold leading-[0.95]" style={{ color: holidayRed ? "var(--red)" : "var(--ink)" }}>
            {d.day}
          </p>
          {children && <div className="mt-3 border-t border-dashed border-rule-strong pt-4">{children}</div>}
        </div>
      ) : (
        <div className="grid grid-cols-[4.25rem_1fr] gap-4 px-4 pb-4 pt-3">
          <div className="text-center">
            <p className="text-[0.78rem] font-semibold" style={{ color: holidayRed ? "var(--red)" : "var(--ink-2)" }}>{TH_DAYS[d.weekday]}</p>
            <p className="num text-[3.4rem] font-extrabold leading-none" style={{ color: holidayRed ? "var(--red)" : "var(--ink)" }}>{d.day}</p>
            <p className="text-[0.75rem] text-ink-3">{TH_MONTHS[d.month].slice(0, 3)}. <span className="num">{String(d.be).slice(2)}</span></p>
          </div>
          <div className="min-w-0">{children}</div>
          {footer && <div className="col-span-2 border-t border-dashed border-rule-strong pt-3">{footer}</div>}
        </div>
      )}
    </article>
  );
  return stacked ? <div className="sheet-stack">{sheet}</div> : sheet;
}
