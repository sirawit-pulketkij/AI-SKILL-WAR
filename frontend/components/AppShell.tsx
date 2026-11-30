"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CalendarDays, ChevronLeft, Home, LogOut, ScrollText } from "lucide-react";
import { adminToken } from "@/lib/auth";
import { bkk, TH_DAYS, TH_MONTHS_SHORT } from "@/lib/thai";

const TABS = [
  { href: "/", label: "วันนี้", icon: CalendarDays, match: (p: string) => p === "/" },
  { href: "/notices", label: "ประกาศ", icon: ScrollText, match: (p: string) => p.startsWith("/notices") },
  { href: "/households", label: "บ้าน", icon: Home, match: (p: string) => p.startsWith("/households") },
];

/**
 * Pages that lay themselves out in columns use up to 1120px; everything else (forms, a single plan, admin)
 * keeps the 640px reading column. A page joins this list in the same change that gives it a wide layout.
 */
const WIDE_PAGES: ((p: string) => boolean)[] = [
  (p) => p === "/", // today: week agenda + detail panel from lg
  (p) => p === "/notices", // filter sidebar + results from lg
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const today = bkk(new Date());
  const admin = pathname.startsWith("/admin");
  const adminSub = admin && pathname !== "/admin";
  const wide = !admin && WIDE_PAGES.some((m) => m(pathname));
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => { queueMicrotask(() => setSignedIn(admin && !!adminToken.get())); }, [admin, pathname]);

  function logout() {
    adminToken.clear();
    setSignedIn(false);
    window.dispatchEvent(new Event("citycal:admin-logout"));
    router.push("/admin");
  }

  const date = (
    <span suppressHydrationWarning className="whitespace-nowrap text-[0.85rem] font-medium text-white">
      {TH_DAYS[today.weekday]} <span className="num text-[1.05rem] font-bold">{today.day}</span> {TH_MONTHS_SHORT[today.month]} <span className="num">{today.be}</span>
    </span>
  );

  return (
    <div className="flex min-h-dvh w-full flex-col">
      <header
        className="sticky top-0 z-30 bg-red text-white"
        style={{ paddingTop: "env(safe-area-inset-top)", paddingLeft: "env(safe-area-inset-left)", paddingRight: "env(safe-area-inset-right)" }}
      >
        {admin ? (
          <div className="mx-auto flex min-h-[48px] max-w-[640px] items-center justify-between gap-2 px-2">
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
              <button onClick={logout} className="inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-[0.88rem] font-medium text-white hover:bg-white/10">
                <LogOut aria-hidden size={16} /> ออก
              </button>
            )}
          </div>
        ) : (
          <div className="mx-auto flex max-w-[1120px] items-center justify-between gap-4 px-4 py-1 md:min-h-16 md:py-0">
            <Link href="/" className="flex min-h-11 shrink-0 items-center font-semibold tracking-tight">
              <span className="flex items-baseline gap-2">
                <span className="text-[1.15rem] md:text-[1.3rem]">ปฏิทินเมือง</span>
                <span className="text-[0.8rem] font-medium text-white">กรุงเทพฯ</span>
              </span>
            </Link>
            <nav aria-label="เมนูหลัก" className="hidden md:block">
              <ul className="flex items-stretch gap-1">
                {TABS.map(({ href, label, icon: Icon, match }) => {
                  const active = match(pathname);
                  return (
                    <li key={href} className="flex">
                      <Link
                        href={href}
                        aria-current={active ? "page" : undefined}
                        className={`relative inline-flex min-h-11 items-center gap-2 rounded-lg px-4 text-[0.98rem] transition-colors hover:bg-white/10 ${active ? "font-bold after:absolute after:inset-x-3 after:-bottom-[10px] after:h-[3px] after:rounded-full after:bg-white" : "font-medium"}`}
                      >
                        <Icon aria-hidden size={19} strokeWidth={active ? 2.4 : 1.8} />
                        {label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </nav>
            {date}
          </div>
        )}
      </header>

      <main className={`mx-auto w-full flex-1 px-4 pt-5 ${wide ? "max-w-[1120px]" : "max-w-[640px]"} ${admin ? "pb-12" : "pb-28 md:pb-12 md:pt-8"}`}>
        {children}
      </main>

      {!admin && (
        <nav
          aria-label="เมนูหลัก"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-rule bg-sheet/95 backdrop-blur-sm md:hidden"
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
