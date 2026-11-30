"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Household } from "@/lib/api";
import { HouseholdForm } from "@/components/HouseholdForm";
import { Notice as Callout } from "@/components/ui";

export default function EditHouseholdPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [h, setH] = useState<Household | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.household(id).then(setH).catch((e) => setError(e.message)); }, [id]);
  if (error) return <Callout tone="error">{error}</Callout>;
  if (!h) return <p className="text-ink-3">กำลังโหลด…</p>;
  return (
    <div>
      <h1 className="mb-6 text-[1.6rem] font-bold tracking-tight">แก้ไข {h.name}</h1>
      <HouseholdForm initial={h} submitLabel="บันทึกการแก้ไข" onSubmit={async (v) => { await api.updateHousehold(id, v); router.push(`/households/${id}`); }} />
    </div>
  );
}
