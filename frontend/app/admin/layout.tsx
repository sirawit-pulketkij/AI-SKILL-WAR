"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { adminToken } from "@/lib/auth";
import { Button, inputClass, Notice as Callout } from "@/components/ui";

/** Every /admin page renders only after the admin token checks out against the API. */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<"checking" | "out" | "in">("checking");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!adminToken.get()) {
      queueMicrotask(() => setState("out"));
      return;
    }
    api.notices().then(() => setState("in")).catch(() => { adminToken.clear(); setState("out"); });
  }, []);

  useEffect(() => {
    const out = () => setState("out");
    window.addEventListener("citycal:admin-logout", out);
    return () => window.removeEventListener("citycal:admin-logout", out);
  }, []);

  async function login(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    adminToken.set(draft.trim());
    try {
      await api.notices();
      setState("in");
      setDraft("");
    } catch (err) {
      adminToken.clear();
      setError(err instanceof ApiError && err.status === 401 ? "รหัสผู้ดูแลไม่ถูกต้อง" : err instanceof Error ? err.message : "เข้าสู่ระบบไม่สำเร็จ");
    } finally { setBusy(false); }
  }

  if (state === "checking") return <p className="text-ink-3">กำลังตรวจสิทธิ์…</p>;

  if (state === "out") {
    return (
      <form onSubmit={login} className="grid gap-4">
        <h1 className="text-[1.6rem] font-bold tracking-tight">สำหรับผู้ดูแลระบบ</h1>
        <p className="text-ink-2">ป้อนประกาศ ดึงค่าฝุ่น และดูการทำงานของ AI ทุกขั้น ใช้รหัสผู้ดูแล (ADMIN_TOKEN) รหัสจะอยู่ในแท็บนี้จนกว่าจะปิด</p>
        <label htmlFor="admintoken" className="text-[0.92rem] font-semibold">รหัสผู้ดูแล</label>
        <input id="admintoken" type="password" autoComplete="current-password" className={inputClass} value={draft} onChange={(e) => setDraft(e.target.value)} />
        {error && <Callout tone="error">{error}</Callout>}
        <Button type="submit" loading={busy} disabled={!draft.trim()}>เข้าสู่ระบบ</Button>
        <Link href="/" className="text-center text-[0.9rem] font-semibold text-ink-2 underline">กลับหน้าผู้ใช้</Link>
      </form>
    );
  }

  return <>{children}</>;
}
