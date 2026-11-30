"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

/**
 * A modal sheet that rises from the bottom of a phone screen. Built on <dialog>, so focus stays inside,
 * Esc closes it and the page behind is inert. Close by the X, Esc, a tap on the dimmed page, or a drag down.
 */
export function BottomSheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const drag = useRef<{ y: number; dy: number } | null>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d || !open) return;
    d.showModal();
    const html = document.documentElement;
    const prev = html.style.overflow;
    html.style.overflow = "hidden";
    return () => {
      html.style.overflow = prev;
      if (d.open) d.close();
    };
  }, [open]);

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    drag.current = { y: e.clientY, dy: 0 };
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!drag.current || !ref.current) return;
    drag.current.dy = Math.max(0, e.clientY - drag.current.y);
    ref.current.style.transform = `translateY(${drag.current.dy}px)`;
  }
  function onPointerUp() {
    const dy = drag.current?.dy ?? 0;
    drag.current = null;
    if (ref.current) ref.current.style.transform = "";
    if (dy > 90) onClose();
  }

  if (!open) return null;
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
      className="animate-sheet-up mx-0 mb-0 mt-auto max-h-[85dvh] w-full max-w-full flex-col rounded-t-3xl open:flex bg-paper p-0 text-ink shadow-[0_-10px_30px_rgb(23_20_15/0.22)] backdrop:bg-ink/45"
    >
      <div
        className="shrink-0 cursor-grab touch-none select-none px-4 pt-2"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <div aria-hidden className="mx-auto h-1.5 w-11 rounded-full bg-rule-strong" />
        <div className="flex items-center justify-between gap-3 pb-1 pt-1">
          <p className="text-[0.95rem] font-semibold text-ink-2">{title}</p>
          <button type="button" onClick={onClose} aria-label="ปิด" className="-mr-2 grid size-11 place-items-center rounded-full text-ink-2 hover:bg-paper-2">
            <X aria-hidden size={22} />
          </button>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4" style={{ paddingBottom: "calc(env(safe-area-inset-bottom) + 20px)" }}>
        {children}
      </div>
    </dialog>
  );
}
