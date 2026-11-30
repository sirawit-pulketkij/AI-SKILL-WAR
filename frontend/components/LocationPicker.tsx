"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";
import { ArrowLeft, Check, LocateFixed, MapPin, Search, TriangleAlert } from "lucide-react";
import { api } from "@/lib/api";
import { BKK_BOUNDS, inBangkok } from "@/lib/geo";

export interface PickedLocation { lat: number; lng: number; road: string | null; soi_number: number | null; district: string | null }

type Place = { name: string; lat: number; lng: number };

/** The pin's tip sits this many px above the map container's centre (it stays clear of the bottom sheet).
 *  Every read and every move goes through this offset so the saved point is exactly under the tip. */
const PIN_TIP_PX = 86;
const reduceMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
type Resolved = { road: string | null; soi_number: number | null; district: string | null } | "outside" | "error";

/** Full-screen picker: the pin stays in the centre, the map moves under it, and the address under the pin is read back. */
export function LocationPicker({ initial, onConfirm, onClose }: {
  initial: { lat: number; lng: number } | null; onConfirm: (p: PickedLocation) => void; onClose: () => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const [center, setCenter] = useState(initial ?? { lat: 13.7563, lng: 100.5018 });
  const [moving, setMoving] = useState(false);
  const [touched, setTouched] = useState(!!initial);
  const [resolved, setResolved] = useState<Resolved | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[] | null>(null);
  const [gpsBusy, setGpsBusy] = useState(false);
  const [gpsMsg, setGpsMsg] = useState<{ tone: "info" | "error"; text: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const L = (await import("leaflet")).default;
      if (cancelled || !el.current || map.current) return;
      const bounds = L.latLngBounds([BKK_BOUNDS.minLat, BKK_BOUNDS.minLng], [BKK_BOUNDS.maxLat, BKK_BOUNDS.maxLng]);
      const m = L.map(el.current, { zoomControl: false, attributionControl: false, minZoom: 10, maxBounds: bounds.pad(0.05), maxBoundsViscosity: 1 });
      const z0 = initial ? 17 : 12;
      m.setView(m.unproject(m.project([center.lat, center.lng], z0).add([0, PIN_TIP_PX]), z0), z0, { animate: false });
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 }).addTo(m);
      m.on("movestart", () => { setMoving(true); setResults(null); });
      m.on("dragstart", () => { setTouched(true); setGpsMsg((g) => (g?.tone === "info" ? null : g)); });
      m.on("moveend", () => {
        setMoving(false);
        const size = m.getSize();
        const c = m.containerPointToLatLng([size.x / 2, size.y / 2 - PIN_TIP_PX]);
        setCenter({ lat: c.lat, lng: c.lng });
      });
      map.current = m;
    })();
    return () => { cancelled = true; map.current?.remove(); map.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // read the address under the pin once the map settles
  useEffect(() => {
    if (moving || !touched) return;
    if (!inBangkok(center.lat, center.lng)) {
      queueMicrotask(() => setResolved("outside"));
      return;
    }
    queueMicrotask(() => setResolved(null));
    const timer = setTimeout(() => {
      api.reverse(center.lat, center.lng).then(setResolved).catch(() => setResolved("error"));
    }, 450);
    return () => clearTimeout(timer);
  }, [center, moving, touched]);

  // search as you type
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      api.searchPlaces(q, false, ctrl.signal).then((r) => setResults(r.results)).catch(() => {});
    }, 400);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [query]);

  /** Move the map so (lat, lng) lands under the pin's tip, not under the container centre. */
  function flyTo(lat: number, lng: number, zoom = 17) {
    const m = map.current;
    setTouched(true);
    if (!m) return;
    const target = m.unproject(m.project([lat, lng], zoom).add([0, PIN_TIP_PX]), zoom);
    if (reduceMotion()) m.setView(target, zoom, { animate: false });
    else m.flyTo(target, zoom, { duration: 0.6 });
  }

  function gps() {
    if (gpsBusy) return;
    // Browsers only give location to https (or localhost); a phone on http://\<LAN IP> is refused silently.
    if (!window.isSecureContext) return setGpsMsg({ tone: "error", text: "ใช้ตำแหน่งปัจจุบันได้เฉพาะเมื่อเปิดผ่าน https ค้นหาชื่อถนนหรือเลื่อนแผนที่แทน" });
    if (!("geolocation" in navigator)) return setGpsMsg({ tone: "error", text: "เบราว์เซอร์นี้หาตำแหน่งไม่ได้ ค้นหาชื่อถนนหรือเลื่อนแผนที่แทน" });
    setGpsBusy(true); setGpsMsg(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsBusy(false);
        const { latitude: lat, longitude: lng, accuracy } = pos.coords;
        if (!inBangkok(lat, lng)) return setGpsMsg({ tone: "error", text: "ตำแหน่งปัจจุบันอยู่นอกกรุงเทพฯ ค้นหาหรือเลื่อนแผนที่แทน" });
        flyTo(lat, lng);
        // Wi-Fi/desktop fixes can be hundreds of metres off; matching works per soi, so say so.
        setGpsMsg(accuracy > 50
          ? { tone: "info", text: `ตำแหน่งนี้คลาดเคลื่อนได้ราว ${Math.round(accuracy / 10) * 10} ม. เลื่อนแผนที่ให้หมุดตรงบ้านก่อนยืนยัน` }
          : { tone: "info", text: "ตรวจว่าหมุดตรงบ้าน แล้วกดยืนยัน" });
      },
      (err) => {
        setGpsBusy(false);
        setGpsMsg({ tone: "error", text: err.code === err.PERMISSION_DENIED
          ? "ไม่ได้รับอนุญาตให้ใช้ตำแหน่ง เปิดสิทธิ์ตำแหน่งในเบราว์เซอร์ หรือค้นหาชื่อถนนแทน"
          : err.code === err.TIMEOUT ? "หาตำแหน่งนานเกินไป ลองอีกครั้ง หรือค้นหาชื่อถนนแทน" : "หาตำแหน่งไม่สำเร็จ ลองอีกครั้ง หรือค้นหาชื่อถนนแทน" });
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    );
  }

  const ok = touched && !moving && resolved !== null && resolved !== "outside";
  const r = typeof resolved === "object" ? resolved : null;
  const title = r ? (r.soi_number && r.road ? `ซอย${r.road} ${r.soi_number}` : r.road ? `ถนน${r.road}` : "ตำแหน่งที่เลือก") : "";

  return (
    <div className="fixed inset-0 z-50 bg-paper" role="dialog" aria-modal="true" aria-label="เลือกตำแหน่งบ้าน">
      <div ref={el} className="absolute inset-0" />

      {/* centre pin: lifts while the map moves */}
      <div className="pointer-events-none absolute left-1/2 z-[500]" style={{ top: `calc(50% - ${PIN_TIP_PX + 4}px)` }}>
        <span className={`absolute -ml-[7px] h-1.5 w-3.5 rounded-full bg-black/25 transition-all ${moving ? "scale-50 opacity-40" : ""}`} />
        <svg width="44" height="58" viewBox="0 0 44 58" aria-hidden className={`absolute -left-[22px] -top-[54px] drop-shadow-md transition-transform duration-150 ${moving ? "-translate-y-3.5" : ""}`}>
          <path d="M22 0C10 0 1 9 1 21c0 15 21 37 21 37s21-22 21-37C43 9 34 0 22 0z" fill="#d21f26" />
          <circle cx="22" cy="21" r="8" fill="#fff" />
        </svg>
        {!touched && (
          <span className="absolute -top-[96px] left-0 -translate-x-1/2 whitespace-nowrap rounded-full bg-ink px-3 py-1.5 text-[0.78rem] text-white">
            เลื่อนแผนที่เพื่อวางหมุดที่บ้านคุณ
          </span>
        )}
      </div>

      {/* top: back + search */}
      <div className="absolute inset-x-0 z-[600] mx-auto max-w-[640px] px-3.5" style={{ top: "calc(env(safe-area-inset-top) + 12px)" }}>
        <div className="flex items-center gap-2">
          <button type="button" onClick={onClose} aria-label="ปิด" className="grid size-11 shrink-0 place-items-center rounded-full bg-sheet shadow-md">
            <ArrowLeft aria-hidden size={20} />
          </button>
          <label className="flex min-h-11 flex-1 items-center gap-2.5 rounded-[14px] bg-sheet px-3.5 shadow-md">
            <Search aria-hidden size={18} className="shrink-0 text-ink-3" />
            <span className="sr-only">ค้นหาสถานที่</span>
            <input type="search" autoComplete="off" enterKeyHint="search" value={query} placeholder="ค้นหาถนน ซอย หรือชื่อหมู่บ้าน"
              onChange={(e) => { setQuery(e.target.value); if (e.target.value.trim().length < 2) setResults(null); }}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault();
                if (query.trim().length >= 2) api.searchPlaces(query.trim(), true).then((x) => setResults(x.results)).catch(() => {});
              }}
              className="min-w-0 flex-1 bg-transparent text-[0.98rem] outline-none placeholder:text-ink-3" />
          </label>
        </div>
        {results && (
          <ul className="mt-2 overflow-hidden rounded-[14px] bg-sheet shadow-lg">
            {results.length === 0 && <li className="px-4 py-3 text-[0.9rem] text-ink-3">ไม่พบ ลองชื่อถนน ซอย หรือเขต · กด Enter เพื่อค้นละเอียดขึ้น</li>}
            {results.slice(0, 5).map((p, i) => (
              <li key={i} className="border-b border-rule last:border-0">
                <button type="button" onClick={() => { flyTo(p.lat, p.lng); setResults(null); setQuery(p.name.split(",")[0]); }}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-paper-2">
                  <span className="grid size-8 shrink-0 place-items-center rounded-full bg-paper-2"><MapPin aria-hidden size={16} className="text-red" /></span>
                  <span className="min-w-0">
                    <span className="block truncate text-[0.92rem] font-semibold">{p.name.split(",")[0]}</span>
                    <span className="block truncate text-[0.78rem] text-ink-3">{p.name.split(",").slice(1, 4).join(",")}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* bottom sheet */}
      <div className="absolute inset-x-0 bottom-0 z-[600] mx-auto max-w-[640px] rounded-t-3xl bg-paper px-5 pt-2 shadow-[0_-8px_30px_rgb(0_0_0/0.18)]" style={{ paddingBottom: "calc(env(safe-area-inset-bottom) + 12px)" }}>
        <div aria-hidden className="mx-auto mb-3 h-1 w-10 rounded-full bg-rule-strong" />
        <p className="text-[0.75rem] font-medium tracking-wide text-ink-3">ตำแหน่งบ้านของคุณ</p>
        <div aria-live="polite">
          {!touched ? (
            <p className="mt-0.5 text-[1.05rem] font-semibold leading-snug">ค้นหา ใช้ตำแหน่งปัจจุบัน หรือเลื่อนแผนที่ให้หมุดตรงบ้าน</p>
          ) : moving || resolved === null ? (
            <div className="mt-1 grid gap-1.5"><span className="h-6 w-3/5 animate-pulse rounded bg-paper-2" /><span className="h-4 w-1/2 animate-pulse rounded bg-paper-2" /></div>
          ) : resolved === "outside" ? (
            <>
              <p className="mt-0.5 text-[1.25rem] font-bold leading-tight">อยู่นอกพื้นที่ให้บริการ</p>
              <p className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-red-wash px-2.5 py-1 text-[0.78rem] font-semibold text-red-deep"><TriangleAlert aria-hidden size={14} /> ตอนนี้รองรับเฉพาะกรุงเทพมหานคร</p>
            </>
          ) : (
            <>
              <p className="mt-0.5 text-[1.25rem] font-bold leading-tight">{resolved === "error" ? "ตำแหน่งที่เลือก" : title}</p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.88rem] text-ink-3">
                <span>{r?.district ? `เขต${r.district} · ` : ""}<span className="num">{center.lat.toFixed(5)}, {center.lng.toFixed(5)}</span></span>
                <span className="inline-flex items-center gap-1 rounded-full bg-ai-wash px-2 py-0.5 text-[0.78rem] font-semibold text-ai"><Check aria-hidden size={13} /> อยู่ในกรุงเทพฯ</span>
              </p>
            </>
          )}
          {gpsMsg && (
            <p role={gpsMsg.tone === "error" ? "alert" : "status"}
              className={`mt-1.5 text-[0.88rem] leading-snug ${gpsMsg.tone === "error" ? "font-semibold text-red-deep" : "text-ink-2"}`}>{gpsMsg.text}</p>
          )}
        </div>
        <div className="mt-3.5 grid grid-cols-[auto_1fr] gap-2.5">
          <button type="button" onClick={gps} disabled={gpsBusy} aria-busy={gpsBusy} aria-label={gpsBusy ? "กำลังหาตำแหน่ง" : "ใช้ตำแหน่งปัจจุบัน"}
            className="inline-flex min-h-[52px] items-center justify-center gap-1.5 rounded-[14px] border border-rule-strong bg-sheet px-3.5 text-[0.95rem] font-semibold text-ink transition-colors hover:border-ink-3 disabled:opacity-70">
            <LocateFixed aria-hidden size={19} className={`shrink-0 text-red ${gpsBusy ? "animate-pulse" : ""}`} />
            {gpsBusy ? "กำลังหา…" : "ตำแหน่งปัจจุบัน"}
          </button>
          <button type="button" disabled={!ok}
            onClick={() => onConfirm({ lat: center.lat, lng: center.lng, road: r?.road ?? null, soi_number: r?.soi_number ?? null, district: r?.district ?? null })}
            className="min-h-[52px] rounded-[14px] bg-red px-4 text-[1rem] font-semibold text-white transition-colors hover:bg-red-deep disabled:bg-rule disabled:text-ink-3">
            ยืนยันตำแหน่งนี้
          </button>
        </div>
        <p className="mt-2 text-center text-[0.72rem] text-ink-3">
          แผนที่ © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">OpenStreetMap contributors</a>
        </p>
      </div>
    </div>
  );
}
