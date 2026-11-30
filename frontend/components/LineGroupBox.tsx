"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import QRCode from "qrcode";
import { BellRing, CheckCircle2, Copy, MessageCircle, TriangleAlert, UserPlus, Users } from "lucide-react";
import { api, type LinePairCode, type LineStatus } from "@/lib/api";
import { CATEGORY_TH, hhmm, shortDate } from "@/lib/thai";
import { Button } from "@/components/ui";

const POLL_MS = 3000;

function Step({ n, icon, title, children }: { n: number; icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className="num flex size-9 shrink-0 items-center justify-center rounded-full bg-ink text-[1.1rem] font-bold text-white" aria-hidden>{n}</span>
      <div className="min-w-0 flex-1 pt-1">
        <p className="flex items-center gap-1.5 font-semibold">{icon}<span>{title}</span></p>
        {children}
      </div>
    </li>
  );
}

/** "แจ้งเตือนในกลุ่ม LINE ครอบครัว": add the bot, invite it to the family group, type the code, then see what will be sent when. */
export function LineGroupBox({ hid }: { hid: string }) {
  const [st, setSt] = useState<LineStatus | null>(null);
  const [asked, setPair] = useState<(LinePairCode & { asked: number }) | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  const load = useCallback(() => api.lineStatus(hid).then(setSt).catch(() => {}), [hid]);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!st?.add_friend_url) return;
    QRCode.toDataURL(st.add_friend_url, { margin: 1, width: 360 }).then(setQr).catch(() => setQr(null));
  }, [st?.add_friend_url]);

  const linkedSincePair = !!(asked && st?.group?.active && st.group.linked_at && Date.parse(st.group.linked_at) >= asked.asked - 60_000);
  const pair = linkedSincePair ? null : asked;
  const [now, setNow] = useState(() => Date.now());
  const waiting = !!pair && Date.parse(pair.expires_at) > now;

  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => { setNow(Date.now()); load(); }, POLL_MS);
    return () => clearInterval(t);
  }, [waiting, load]);

  async function askCode() {
    setBusy(true); setNote(null);
    try { const p = await api.linePairCode(hid); setPair({ ...p, asked: Date.now() }); }
    catch (e) { setNote({ tone: "error", text: e instanceof Error ? e.message : "ขอรหัสไม่สำเร็จ ลองอีกครั้ง" }); }
    finally { setBusy(false); }
  }

  async function copy(text: string) {
    try { await navigator.clipboard.writeText(text); setNote({ tone: "ok", text: "คัดลอกแล้ว ไปวางในกลุ่ม LINE ครอบครัวได้เลย" }); }
    catch { setNote({ tone: "ok", text }); }
  }

  if (!st) return null;
  const linked = st.group?.active === true;
  const left = st.group !== null && !st.group.active;
  const showSteps = !linked || !!pair;

  return (
    <div className="mt-4 rounded-[var(--radius-sheet)] border border-rule bg-sheet p-4">
      <p className="flex items-center gap-1.5 font-semibold"><MessageCircle aria-hidden size={18} /> แจ้งเตือนในกลุ่ม LINE ครอบครัว</p>
      <p className="mt-0.5 text-[0.88rem] text-ink-2">ส่งเรื่องที่กระทบบ้านนี้เข้ากลุ่มที่ผู้สูงอายุและลูกหลานอยู่ด้วยกัน ตัวหนังสือใหญ่ มีปุ่ม “รับทราบ” และ “ขอให้ช่วย”</p>

      {!st.configured && <p className="mt-3 text-[0.85rem] text-ink-3">ผู้ดูแลระบบยังไม่ได้ตั้งค่า LINE ข้อความจะยังไม่ถูกส่ง แต่ดูรายการที่จะส่งด้านล่างได้</p>}

      {linked && !pair && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-ai"><CheckCircle2 aria-hidden size={19} /> เชื่อมกับกลุ่ม {st.group!.name} แล้ว</p>
          <Button variant="secondary" className="min-h-11" onClick={askCode} loading={busy}>เปลี่ยนกลุ่ม</Button>
        </div>
      )}
      {left && !pair && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-red-deep"><TriangleAlert aria-hidden size={19} /> บอตออกจากกลุ่มแล้ว ข้อความจะไม่ถูกส่ง</p>
          <Button className="min-h-11" onClick={askCode} loading={busy}>เชื่อมใหม่</Button>
        </div>
      )}

      {showSteps && (
        <ol className="mt-4 grid gap-4">
          <Step n={1} icon={<UserPlus aria-hidden size={17} />} title="เพิ่มเพื่อนบัญชีปฏิทินเมือง">
            {st.add_friend_url ? (
              <div className="mt-2 flex flex-wrap items-center gap-3">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {qr && <img src={qr} alt={`คิวอาร์โค้ดเพิ่มเพื่อน ${st.basic_id ?? ""}`} width={132} height={132} className="rounded-md border border-rule" />}
                <a href={st.add_friend_url} target="_blank" rel="noopener noreferrer"
                  className="inline-flex min-h-11 items-center gap-1.5 rounded-[var(--radius-control)] bg-ink px-4 font-semibold text-white hover:bg-ink-2">
                  <UserPlus aria-hidden size={16} /> เพิ่มเพื่อนใน LINE
                </a>
              </div>
            ) : <p className="mt-1 text-[0.85rem] text-ink-3">ยังไม่ได้ตั้งค่าบัญชี LINE</p>}
          </Step>
          <Step n={2} icon={<Users aria-hidden size={17} />} title="เชิญบัญชีนี้เข้ากลุ่ม LINE ครอบครัว">
            <p className="mt-0.5 text-[0.88rem] text-ink-2">ในกลุ่ม กดเมนู แล้วเลือก “เชิญ” ค้นหาบัญชีปฏิทินเมือง</p>
          </Step>
          <Step n={3} icon={<MessageCircle aria-hidden size={17} />} title="พิมพ์ข้อความนี้ในกลุ่ม">
            {pair ? (
              <div className="mt-2">
                <div className="flex flex-wrap items-center gap-2">
                  <code className="num rounded-[var(--radius-control)] border border-rule-strong bg-paper px-4 py-2 text-[1.5rem] font-bold tracking-wide">{pair.command}</code>
                  <Button variant="secondary" className="min-h-11" onClick={() => copy(pair.command)}><Copy aria-hidden size={16} /> คัดลอก</Button>
                </div>
                {waiting ? (
                  <p className="mt-2 flex items-center gap-1.5 text-[0.85rem] text-ink-2"><span className="size-2 animate-pulse rounded-full bg-red" aria-hidden /> รอข้อความจากกลุ่ม… รหัสใช้ได้ถึง {hhmm(pair.expires_at)} น.</p>
                ) : (
                  <p className="mt-2 text-[0.85rem] text-ink-3">รหัสหมดอายุแล้ว <button type="button" className="font-semibold text-red underline" onClick={askCode}>ขอรหัสใหม่</button></p>
                )}
              </div>
            ) : (
              <Button className="mt-2 min-h-11" onClick={askCode} loading={busy}>ขอรหัสเชื่อมกลุ่ม</Button>
            )}
          </Step>
        </ol>
      )}

      {note && <p className={`mt-3 text-[0.85rem] ${note.tone === "error" ? "text-red-deep" : "text-ink-2"}`} role="status">{note.text}</p>}

      <div className="mt-4 border-t border-dashed border-rule-strong pt-3">
        <p className="flex items-center gap-1.5 text-[0.92rem] font-semibold"><BellRing aria-hidden size={16} /> ข้อความที่กำลังจะส่งเข้ากลุ่ม</p>
        {st.upcoming.length === 0 ? (
          <p className="mt-1 text-[0.85rem] text-ink-3">ยังไม่มี เมื่อมีประกาศที่กระทบบ้านนี้ จะขึ้นที่นี่พร้อมเวลาส่ง</p>
        ) : (
          <ul className="mt-2 divide-y divide-rule">
            {st.upcoming.map((u) => (
              <li key={u.id} className="flex items-baseline gap-3 py-2">
                <span className="num w-28 shrink-0 text-[1.05rem] font-bold">{shortDate(u.send_at)} {hhmm(u.send_at)}</span>
                <span className="min-w-0 text-[0.9rem]">
                  <span className="font-semibold">{u.kind_label}</span>
                  <span className="text-ink-2"> · {u.title ?? CATEGORY_TH[u.category ?? "other"]}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2 text-[0.8rem] text-ink-3">เวลาส่งคิดจากหน้าตั้งค่าบ้าน (เตือนคืนก่อน เตือนเช้า และช่วงห้ามรบกวน) แก้ได้ที่ปุ่ม “แก้ไข”</p>
      </div>
    </div>
  );
}
