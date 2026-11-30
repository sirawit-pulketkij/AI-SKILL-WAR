"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CalendarDays, ChevronLeft, Home, LogOut, ScrollText } from "lucide-react";
import { adminToken } from "@/lib/auth";
import { bkk, TH_DAYS, TH_MONTHS_SHORT } from "@/lib/thai";

const TABS = [
  { href: "/", label: "วันนี้", icon: CalendarDays, match: (p: string) => p === "/" },
  { href: "/notices", label: "ประกาศ", icon: ScrollText, match: (p: string) => p.startsWith("/notices") || p.includes("/notices/") },
  { href: "/households", label: "บ้าน", icon: Home, match: (p: string) => p.startsWith("/households") },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const today = bkk(new Date());
  const admin = pathname.startsWith("/admin");
  const adminSub = admin && pathname !== "/admin";
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => { queueMicrotask(() => setSignedIn(admin && !!adminToken.get())); }, [admin, pathname]);

  function logout() {
    adminToken.clear();
    setSignedIn(false);
    window.dispatchEvent(new Event("citycal:admin-logout"));
    router.push("/admin");
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[640px] flex-col">
      <header className="sticky top-0 z-30 bg-red text-white" style={{ paddingTop: "env(safe-area-inset-top)" }}>
        {admin ? (
          <div className="flex min-h-[48px] items-center justify-between gap-2 px-2">
            {adminSub ? (
              <Link href="/admin" className="inline-flex min-h-11 items-center gap-0.5 rounded-lg pl-1 pr-3 font-semibold hover:bg-white/10">
                <ChevronLeft aria-hidden size={22} /> แดชบอร์ด
              </Link>
            ) : (
              <Link href="/admin" className="flex items-baseline gap-2 px-2 font-semibold tracking-tight">
                <span className="text-[1.15rem]">ปฏิทินเมือง</span>
                <span className="rounded bg-white/15 px-1.5 py-0.5 text-[0.75rem] font-semibold">ผู้ดูแล</span>
              </Link>
            )}
            {signedIn && (
              <button onClick={logout} className="inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-[0.88rem] font-medium text-white/90 hover:bg-white/10 hover:text-white">
                <LogOut aria-hidden size={16} /> ออก
              </button>
            )}
          </div>
        ) : (
          <div className="flex items-center justify-between px-4 py-2.5">
            <Link href="/" className="flex items-baseline gap-2 font-semibold tracking-tight">
              <span className="text-[1.15rem]">ปฏิทินเมือง</span>
              <span className="text-[0.8rem] font-medium text-white/80">กรุงเทพฯ</span>
            </Link>
            <span suppressHydrationWarning className="text-[0.85rem] font-medium text-white/90">
              {TH_DAYS[today.weekday]} <span className="num text-[1.05rem] font-bold">{today.day}</span> {TH_MONTHS_SHORT[today.month]} <span className="num">{today.be}</span>
            </span>
          </div>
        )}
      </header>

      <main className={`flex-1 px-4 pt-5 ${admin ? "pb-12" : "pb-28"}`}>{children}</main>

      {!admin && (
      <nav
        aria-label="เมนูหลัก"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-rule bg-sheet/95 backdrop-blur-sm"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        <ul className="mx-auto grid max-w-[640px] grid-cols-3">
          {TABS.map(({ href, label, icon: Icon, match }) => {
            const active = match(pathname);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-[60px] flex-col items-center justify-center gap-0.5 text-[0.78rem] font-medium transition-colors ${active ? "text-red" : "text-ink-3 hover:text-ink"}`}
                >
                  <Icon aria-hidden size={22} strokeWidth={active ? 2.4 : 1.8} />
                  {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      )}
    </div>
  );
}
