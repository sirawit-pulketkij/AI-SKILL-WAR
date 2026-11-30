"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight, FileUp, Link2, RefreshCw, Type } from "lucide-react";
import { api } from "@/lib/api";
import { Button, inputClass, Notice as Callout } from "@/components/ui";

type Mode = "text" | "url" | "file";

export default function NewNoticePage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("text");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [householdCount, setHouseholdCount] = useState<number | null>(null);

  useEffect(() => {
    api.dashboard().then((d) => setHouseholdCount(d.households.total)).catch(() => {});
  }, []);

  async function submit() {
    setError(null);
    setBusy(true);
    try {
      const res = mode === "text" ? await api.createNotice(text.trim())
        : mode === "url" ? await api.fetchNotice(url.trim())
        : await api.uploadNotice(file!);
      router.push(`/admin/notices/${res.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "ส่งไม่สำเร็จ");
      setBusy(false);
    }
  }

  const ready = mode === "text" ? text.trim().length > 0 : mode === "url" ? url.trim().length > 0 : !!file;
  const MODES: { key: Mode; label: string; icon: typeof Type }[] = [
    { key: "text", label: "วางข้อความ", icon: Type }, { key: "url", label: "ลิงก์", icon: Link2 }, { key: "file", label: "ไฟล์ PDF", icon: FileUp },
  ];

  return (
    <div>
      <h1 className="text-[1.6rem] font-bold leading-tight tracking-tight">วางประกาศจากหน่วยงาน</h1>
      <p className="mt-1 text-ink-2">น้ำไม่ไหล ไฟดับ ปิดถนน หรือค่าฝุ่น AI จะอ่าน หาว่าบ้านไหนโดน แล้ววางสิ่งที่ต้องทำลงปฏิทินของบ้านนั้น</p>

      {householdCount === 0 && (
        <div className="mt-4"><Callout title="ยังไม่มีบ้านในระบบ">ให้ผู้ใช้สมัครบ้านก่อน ไม่อย่างนั้นจะไม่มีใครได้รับแจ้ง</Callout></div>
      )}

      <div role="tablist" aria-label="วิธีส่งประกาศ" className="mt-5 grid grid-cols-3 gap-1 rounded-[var(--radius-control)] bg-paper-2 p-1">
        {MODES.map(({ key, label, icon: Icon }) => (
          <button key={key} role="tab" aria-selected={mode === key} onClick={() => setMode(key)}
            className={`flex min-h-11 items-center justify-center gap-1.5 rounded-lg text-[0.9rem] font-semibold transition-colors ${mode === key ? "bg-sheet text-ink shadow-sm" : "text-ink-3 hover:text-ink"}`}>
            <Icon aria-hidden size={16} /> {label}
          </button>
        ))}
      </div>

      <div className="mt-4">
        {mode === "text" && (
          <div className="sheet px-4 pb-4 pt-6">
            <label htmlFor="notice" className="sr-only">ข้อความประกาศ</label>
            <textarea id="notice" value={text} onChange={(e) => setText(e.target.value)} rows={9}
              placeholder="วางข้อความประกาศ เช่น การประปานครหลวงจะดำเนินการ… ส่งผลให้น้ำประปาไม่ไหล…"
              className="w-full resize-y bg-transparent font-doc text-[1.02rem] leading-relaxed text-ink placeholder:text-ink-3 focus:outline-none" />
          </div>
        )}
        {mode === "url" && (
          <input type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://… หน้าประกาศของ กปน. / กฟน. / กทม." className={inputClass} aria-label="ลิงก์ประกาศ" />
        )}
        {mode === "file" && (
          <label className="flex min-h-28 cursor-pointer flex-col items-center justify-center gap-1 rounded-[var(--radius-sheet)] border-2 border-dashed border-rule-strong bg-sheet px-4 text-center hover:border-ink-3">
            <FileUp aria-hidden size={24} className="text-ink-3" />
            <span className="font-semibold">{file ? file.name : "เลือกไฟล์ PDF, HTML หรือ TXT"}</span>
            <span className="text-[0.82rem] text-ink-3">ไฟล์ภาพสแกนยังอ่านไม่ได้</span>
            <input type="file" accept=".pdf,.html,.htm,.txt" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
        )}
      </div>

      {error && <div className="mt-3"><Callout tone="error">{error}</Callout></div>}

      <Button className="mt-4 w-full" onClick={submit} disabled={!ready} loading={busy}>ให้ AI อ่านประกาศ</Button>

      <Link href="/admin/sources" className="mt-6 flex items-center gap-3 rounded-[var(--radius-sheet)] border border-rule bg-sheet px-4 py-3 hover:border-ink-3">
        <RefreshCw aria-hidden size={20} className="shrink-0 text-ai" />
        <span className="min-w-0 flex-1 text-[0.88rem] text-ink-2">
          <span className="block font-semibold text-ink">ค่าฝุ่น น้ำ ไฟ และถนน ซิงค์เองอัตโนมัติ</span>
          ไม่ต้องกดดึงเอง ดูสถานะและสั่งซิงค์ได้ที่หน้าแหล่งข้อมูล
        </span>
        <ChevronRight aria-hidden size={18} className="shrink-0 text-ink-3" />
      </Link>

    </div>
  );
}
