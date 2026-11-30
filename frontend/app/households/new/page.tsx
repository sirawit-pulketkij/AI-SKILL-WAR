"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { activeHousehold, myHouseholds } from "@/lib/auth";
import { EMPTY_HOUSEHOLD, HouseholdForm } from "@/components/HouseholdForm";

export default function NewHouseholdPage() {
  const router = useRouter();
  return (
    <div>
      <h1 className="mb-1 text-[1.6rem] font-bold tracking-tight">ตั้งค่าบ้านครั้งเดียว</h1>
      <p className="mb-6 text-ink-2">หลังจากนี้ ระบบจะมาหาคุณเองเฉพาะวันที่มีเรื่องกระทบบ้านจริง</p>
      <HouseholdForm initial={EMPTY_HOUSEHOLD} submitLabel="บันทึกบ้าน" onSubmit={async (v) => {
        const h = await api.createHousehold(v);
        myHouseholds.save(h.id, h.ics_token, h.name);
        activeHousehold.set(h.id);
        router.push(`/households/${h.id}?created=1`);
      }} />
    </div>
  );
}
