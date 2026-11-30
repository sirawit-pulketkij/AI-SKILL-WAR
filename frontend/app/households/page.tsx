"use client";

import Link from "next/link";
import { ChevronRight, Plus } from "lucide-react";
import { HOUSING_TH } from "@/lib/thai";
import { useMyHouseholds } from "@/lib/useMyHouseholds";
import { Notice as Callout } from "@/components/ui";

export default function HouseholdsPage() {
  const { list } = useMyHouseholds();

  return (
    <div>
      <h1 className="text-[1.6rem] font-bold tracking-tight">บ้านของฉัน</h1>
      <p className="mt-1 text-ink-2">บ้านที่บันทึกไว้ในเครื่องนี้ ข้อมูลบ้านเห็นได้เฉพาะเครื่องที่มีลิงก์ของบ้านนั้น</p>

      <Link href="/households/new" className="mt-5 flex min-h-12 items-center justify-center gap-2 rounded-[var(--radius-control)] bg-red px-5 font-semibold text-white hover:bg-red-deep">
        <Plus aria-hidden size={18} /> เพิ่มบ้าน
      </Link>

      {list && list.length === 0 && (
        <div className="mt-6"><Callout title="ยังไม่มีบ้านในเครื่องนี้">เพิ่มบ้านของคุณ หรือเปิดลิงก์บ้านที่บันทึกไว้จากเครื่องอื่น</Callout></div>
      )}

      <ul className="mt-6 grid gap-3">
        {list?.map((h) => (
          <li key={h.id}>
            <Link href={`/households/${h.id}`} className="flex items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3.5 hover:border-ink-3">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 font-semibold">{h.name}</p>
                <p className="text-[0.85rem] text-ink-3">เขต{h.district}{h.road ? ` · ถ.${h.road}` : ""}{h.soi_number ? ` ซ.${h.soi_number}` : ""} · {HOUSING_TH[h.housing]}</p>
              </div>
              {h.google_connected && <span className="rounded-full bg-ai-wash px-2 py-0.5 text-[0.72rem] font-semibold text-ai">Google</span>}
              <ChevronRight aria-hidden size={18} className="text-ink-3" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
