"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { activeHousehold, myHouseholds } from "@/lib/auth";
import { Notice as Callout } from "@/components/ui";

/** Opens a household from a link like /households/open#<id>.<token>. The fragment never reaches the server. */
export default function OpenHouseholdPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const [id, token] = window.location.hash.slice(1).split(".");
    history.replaceState(null, "", "/households/open");
    if (!id || !token) {
      queueMicrotask(() => setError("ลิงก์ไม่ครบ ลองคัดลอกลิงก์บ้านอีกครั้ง"));
      return;
    }
    api.household(id, token)
      .then((h) => {
        myHouseholds.save(h.id, token, h.name);
        activeHousehold.set(h.id);
        router.replace(`/households/${h.id}`);
      })
      .catch(() => setError("ลิงก์นี้ใช้ไม่ได้ บ้านอาจถูกลบไปแล้ว"));
  }, [router]);

  return error ? <Callout tone="error">{error}</Callout> : <p className="text-ink-3">กำลังเปิดบ้าน…</p>;
}
