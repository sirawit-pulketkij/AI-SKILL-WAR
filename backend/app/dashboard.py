"""Admin dashboard: aggregate numbers only. Real households never appear by name, address or token."""

from collections import Counter
from datetime import datetime, timedelta

from .models import NEED_LABELS_TH, Household, NoticeRecord
from .pipeline.match import CRITICAL_NEEDS
from .pipeline.retention import notice_expired

LEVEL_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}
AI_STEPS = ("classify", "extract", "ground", "advise")
VULNERABLE = sorted(set().union(*CRITICAL_NEEDS.values()))


def _need_counts(households: list[Household], only: list[str] | None = None) -> list[dict]:
    c = Counter(n for h in households for n in set(h.all_needs) if only is None or n in only)
    return [{"need": n, "label": NEED_LABELS_TH[n], "count": k} for n, k in c.most_common()]


def build_dashboard(households: list[Household], notices: list[NoticeRecord], now: datetime, primary: str) -> dict:
    by_id = {h.id: h for h in households}
    current = [n for n in notices if n.status == "done" and not notice_expired(n, now)]

    worst: dict[str, tuple[str, bool]] = {}
    for n in current:
        for i in n.impacts:
            if i.level == "none" or i.household_id not in by_id:
                continue
            level, urgent = worst.get(i.household_id, ("none", False))
            worst[i.household_id] = (i.level if LEVEL_RANK[i.level] > LEVEL_RANK[level] else level, urgent or i.urgent)
    affected = [by_id[hid] for hid in worst]

    today = now.date()
    days = []
    for d in range(7):
        day = today + timedelta(days=d)
        items = []
        for n in current:
            w = next((w for w in n.structured.windows if w.start.date() <= day <= w.end.date()), None)
            if w is None:
                continue
            hit = [i for i in n.impacts if i.level != "none" and i.household_id in by_id]
            items.append({"id": n.id, "title": n.structured.title, "category": n.structured.category, "origin": n.origin,
                          "start": w.start.isoformat(), "end": w.end.isoformat(), "all_day": w.all_day,
                          "affected": len(hit), "urgent": sum(1 for i in hit if i.urgent)})
        items.sort(key=lambda x: x["start"])
        days.append({"date": day.isoformat(), "notices": items})

    attention = []
    for n in notices[:60]:
        title = n.structured.title if n.structured else n.raw_text.strip().split("\n")[0][:70]
        if n.status == "failed":
            attention.append({"id": n.id, "kind": "failed", "title": title, "detail": n.message or "ระบบอ่านประกาศนี้ไม่สำเร็จ"})
        elif n in current:
            ground = next((t for t in n.trace if t.key == "ground"), None)
            if ground is not None and ground.status == "warn":
                attention.append({"id": n.id, "kind": "ground", "title": title, "detail": "แปลงพื้นที่เป็นแผนที่ได้ไม่ครบ ระบบจับคู่จากชื่อถนนและเลขซอยแทน" + (f" ({ground.detail})" if ground.detail else "")})
            urgent = sum(1 for i in n.impacts if i.urgent and i.household_id in by_id)
            if urgent:
                attention.append({"id": n.id, "kind": "urgent", "title": title, "detail": f"{urgent} บ้านมีผู้ป่วยหรืออุปกรณ์การแพทย์และกระทบสูง"})

    finished = [n for n in notices if n.status in ("done", "failed", "rejected")]
    step_ms: dict[str, list[int]] = {k: [] for k in AI_STEPS}
    total_ms: list[int] = []
    ai_calls = fallback = ground_warn = corrections = 0
    for n in finished:
        if n.trace and all(t.ms is not None for t in n.trace):
            total_ms.append(sum(t.ms for t in n.trace))
        for t in n.trace:
            if t.key in step_ms and t.ms is not None and t.status != "skipped":
                step_ms[t.key].append(t.ms)
            if t.actor == "ai" and t.provider:
                ai_calls += 1
                fallback += t.provider != primary
            if t.key == "ground" and t.status == "warn":
                ground_warn += 1
            if t.key == "guard" and isinstance(t.data, dict):
                corrections += len(t.data.get("corrections") or [])

    def avg(xs: list[int]) -> int | None:
        return round(sum(xs) / len(xs)) if xs else None

    return {
        "households": {
            "total": len(households),
            "google_connected": sum(h.google_connected for h in households),
            "vulnerable": _need_counts(households, VULNERABLE),
            "districts": [{"district": d, "count": k} for d, k in Counter(h.district for h in households).most_common(8)],
        },
        "notices": {
            "current": len(current),
            "past": sum(1 for n in notices if n.status == "done" and notice_expired(n, now)),
            "running": sum(1 for n in notices if n.status in ("queued", "running")),
            "rejected": sum(1 for n in notices if n.status == "rejected"),
            "failed": sum(1 for n in notices if n.status == "failed"),
            "by_category": dict(Counter(n.structured.category for n in current)),
        },
        "reach": {
            "affected": len(worst),
            "urgent": sum(1 for _, u in worst.values() if u),
            "by_level": {lv: sum(1 for x, _ in worst.values() if x == lv) for lv in ("high", "medium", "low")},
            "vulnerable": _need_counts(affected, VULNERABLE),
            "districts": [{"district": d, "count": k} for d, k in Counter(h.district for h in affected).most_common(5)],
        },
        "upcoming": days,
        "attention": attention,
        "ai": {
            "runs": len(finished),
            "avg_total_ms": avg(total_ms),
            "avg_step_ms": {k: avg(v) for k, v in step_ms.items()},
            "ai_calls": ai_calls,
            "fallback_calls": fallback,
            "guard_corrections": corrections,
            "ground_warnings": ground_warn,
            "coverage_repaired": sum(1 for n in finished for p in n.plans if p.coverage_repaired),
            "plans": sum(len(n.plans) for n in finished),
        },
    }
