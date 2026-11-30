# Design Document — AI pipeline

## Overview

```
raw text ─clean─▶ text ─classify(LLM)─▶ ClassifyOut ─extract(LLM)─▶ ExtractOut ─guard(code)─▶ NoticeStructured
   ─ground(LLM agent + OSM tools, code validators)─▶ geometries ─match(code)─▶ Impact per household
   ─advise(LLM + code hints, coverage repair)─▶ HouseholdPlan ─calendar(code)─▶ CalendarEvent (.ics / Google)
Live feeds (sync) ─parse+filter(code)─▶ raw text ─▶ same pipeline.   Air4Thai ─▶ PM2.5 notice (code match + LLM plan)
```

Principles: the model reads language and writes plans; code decides who is affected and computes every number,
time and distance. Every LLM call goes through `router.generate_json(system, user, Schema, temperature)` (returns
`(value, Routed)`; `Routed.provider` is shown in the trace) or `router.run_tools(system, user, tools, execute,
max_steps, should_stop=..., on_restart=...)` (returns `(ToolRunResult, Routed)`). Tests use `FakeProvider`, which
answers `generate_json` from a queue keyed by **schema class name** (`ClassifyOut`, `ExtractOut`, `PlanOut`,
`ProfileOut`) and replays a scripted list of tool calls in `run_tools` — so use exactly these schemas from
`app.models` / `understand.ProfileOut`.

Scaffold modules you call (already in the repo, do not rewrite): `app.models` (all contracts, `NEED_LABELS_TH`),
`app.config.Settings`, `app.db.Database`, `app.state.AppState` (`st.settings`, `st.db`, `st.osm`, `st.google`,
`st.router()`), `app.llm.*`, `app.pipeline.osm` (`OSMClient.road_lines(road)`, `soi_lines(road, soi)`,
`search_place(q, limit=5)`, `district_polygon(name)`, `normalize_road`, `split_soi`, `OSMError`),
`app.pipeline.geometry` (`length_m`, `distance_m`, `junction`, `segment_between`, `buffer_m`, `to_geojson`,
`from_geojson`, `to_m`, `to_deg`, `in_bangkok(lng, lat)`), `app.calendar.google`, `app.calendar.ics`.

## K1 · preprocess.py and understand.py

**preprocess** — pure code.
- `THAI_DIGITS` translate table; `THAI_MONTHS` maps full and abbreviated Thai month names (มกราคม/ม.ค. … ธันวาคม/ธ.ค.) to 1–12; `MAX_CHARS = 6000`.
- `html_to_text`: drop `<script|style|noscript|svg|nav|footer|header>…</…>`, `<br>`/`</p>`/`</div>`/`</li>`/`</hN>`/`</tr>` → newline, strip tags, `html.unescape`.
- `pdf_to_text(bytes)`: pypdf, join page texts.
- `clean_text`: html_to_text only if the text has tags; Thai digits → Arabic; remove U+200B/U+FEFF, NBSP → space; `–—−` → `-`; re-join PDF-split Thai vowels; collapse spaces/tabs, blank lines; strip each line; cut to `MAX_CHARS`.
- `to_gregorian_year(y)`: `y < 100` → `y + 2500`; then `y - 543` if `y > 2400`.
- `parse_thai_dates(text, default_year=None) -> list[date]`: regex day + month name + optional `พ.ศ.` + optional 2–4 digit year.
- `parse_time_range(text) -> ("HH:MM", "HH:MM") | None`: `H[.:]MM [น.] (-|ถึง|ถึงเวลา) H[.:]MM`; reject hour > 23 (start) / > 24 (end) or minutes > 59; end hour 24 → `23:59`.
- `normalize_for_match` (Thai digits, unify dashes, drop whitespace and quotes) and `evidence_in_text(evidence, text)` (non-empty and normalised substring).

**understand**
- `BKK = timezone(timedelta(hours=7))` (imported by many modules and tests).
- `classify(router, text)` → `router.generate_json(CLASSIFY_SYSTEM, f"<text>\n{text}\n</text>", ClassifyOut, temperature=0)`.
- `extract(router, text, today)` → user message states the reference date (`YYYY-MM-DD`) and wraps the notice in `<notice>`; schema `ExtractOut`, temperature 0.
- Write the two system prompts (Thai) yourself from Requirement 2.1–2.2.
- `guard_extraction(out, cls, text, today) -> (NoticeStructured, notes)` per Requirement 2.3–2.6. Note texts must contain: `แก้วันที่` when a date is corrected, `แก้เวลาเป็น` when a time is corrected, `ตัดพื้นที่` when an area is dropped, `ตัดช่วงเวลาที่อ่านวันที่ไม่ได้` when a window has no date. Strip `ถนน` from road names. `title[:80]`, `agency_advice[:5]`, agency/category from `cls`, effect/reason/pm25 from `out`.
- `ProfileOut(BaseModel)`: `needs: list[NeedTag]`, `extra_notes: list[str]`, `evidence: list[str]` (with Field descriptions). `understand_profile(router, notes_text) -> (ProfileOut, provider)`: notes wrapped in `<notes>` and cut to 1500 chars; keep only evidence found in the notes; `extra_notes[:5]`.

## K2 · geocode.py (agent)

- `MAX_LEN_M = {"soi_range": 6000, "road_segment": 8000, "whole_road": 25000}`.
- Tools (`ToolSpec(name, description, json_schema)`), args → result shapes. The web trace reads `found`, `candidates`, `rejected`, `ok`, `length_m`, `osm_name`, `lat`, `lng`, `hint`, `error`:
  - `lookup_road{road}` → `{found, osm_names[:5], parts, total_length_m}`.
  - `lookup_soi_junction{road, soi}` → junction of the soi with the main road when the gap < 150 m: `{found: true, lat, lng, gap_m, osm_name, source: "osm_roads"}`; else try `search_place("ซอย{road} {soi}")` / `"{road} ซอย {soi}"` and snap a candidate within 600 m onto the road (`source: "nominatim"`); else `{found: false, hint}`.
  - `lookup_soi_range{road, soi_from, soi_to}` → range wider than 80 → error; find every soi junction (both parities) with gap < 150 m; fewer than 2 → `{found: false, found_sois, hint}`; else order them along the main road, drop outliers more than 4 km from the median, return `{found: true, found_sois, missing[:40], start{lat,lng,soi}, end{lat,lng,soi}, span_m}`.
  - `search_place{query, near_road?}` → `{candidates}`; with `near_road`, each candidate gets `distance_to_road_m`.
  - `submit_segment{area_index, road, start, end, note?}` → reject if either point is > 400 m from the road; segment = `segment_between`; reject if outside Bangkok, longer than `MAX_LEN_M[kind]` (default 8000), more than 300 m from the stated district polygon, or shorter than 30 m; accept → `{ok: true, length_m}`, confidence base 0.9 (soi_range) / 0.82.
  - `submit_whole_road{area_index, road, district?}` → union of road lines, clipped to the district polygon (+50 m) when given; max 25 km; confidence base 0.75, method `whole_road`.
  - `submit_point{area_index, point, radius_m}` → radius clamped to 50–1500 m, buffer; confidence base 0.7, method `place_radius`.
  - `give_up{area_index, reason}` → method `gave_up`.
  - Rejection result: `{ok: false, rejected: [reasons], attempt: n}`; confidence = `max(0.3, base - 0.1 × rejections)`. OSMError → `{ok: false, error: "แหล่งข้อมูลแผนที่ไม่ตอบสนอง: …"}`; bad args → `{ok: false, error: "bad arguments: …"}`.
- `GroundingRun` dataclass (`areas`, `results: dict[int, AreaGeometry]`, `rejections`, `log`, `done()`).
- `Grounder(router, osm, max_steps, budget_s=90.0, on_progress=lambda log: None)`; `await ground(areas) -> (list[AreaGeometry] in area order, tool_log, provider | None)`. District areas skip the agent. Run the agent with `asyncio.wait_for(..., timeout=budget_s)`; `should_stop=run.done`; `on_restart` clears non-district results when the fallback model restarts. Log `llm_error` / `time_budget` entries instead of raising. Unresolved → `AreaGeometry(area_index=i, method="unresolved", notes=[...])`. Write the agent's Thai system prompt yourself from Requirement 3 (never invent coordinates; soi_range → lookup_soi_range then submit_segment; road_segment → search_place both ends with near_road; try official/old road names; correct after a rejection, at most 2 tries per area, then give_up; finish every area_index).

## K3 · schedule.py and match.py

**schedule** — pure code.
- `AWAY_PATTERNS = {"office", "hybrid", "student", "shift_night"}`; `DAYS_TH` Monday-first.
- `work_days(h)`: `h.work_days` if set, else office/student Mon–Fri, shift_night every day, others none.
- `away_intervals(h, start, end)`: for each work day from midnight of the day before `start` up to `end`, the interval `work_start or leave_time` → `work_end or return_time` (crossing midnight allowed), clipped to the window. Non-away patterns → [].
- `presence(h, start, end)`: `home` if no overlap, `away` if overlap ≥ 90 % of the window, else `partly`.
- `asleep_during(h, start, end)`: same day iteration as away_intervals; true when any `sleep_start`–`sleep_end` interval (crossing midnight allowed) overlaps the window.
- `describe(h)`: Thai text like `จันทร์, อังคาร 07:30–18:30`, `ทุกวัน …`, or `อยู่บ้านเกือบตลอด`.

**match** — pure code, Requirement 4.
- `CRITICAL_NEEDS = {"power_off": {oxygen_concentrator, cpap, home_dialysis, air_mattress, insulin_fridge, nebulizer, bedridden, high_floor_elevator}, "no_water": {infant, home_dialysis, bedridden, water_pump_dependent}, "low_pressure": {home_dialysis, water_pump_dependent, high_floor_elevator}, "air_quality": {asthma_allergy, heart_lung, infant, pregnant}, "road_closed": {wheelchair}}` (the dashboard imports it). `LEVELS = ["none", "low", "medium", "high"]`.
- Same road = `normalize_road` equal ignoring spaces. Soi in range: between `min/max(soi_from, soi_to)` and the right parity for side odd/even.
- Per area, in this order (geometry from `notice.geometries` with the same `area_index`; base confidence = that geometry's confidence, 0 when none; distance via `geometry.distance_m(geom, Point(h.lng, h.lat))`): (1) symbolic check on the same road — soi_range with household soi in range = symbolic hit, out of range or wrong side = symbolic miss (reason `ซ.N อยู่นอกช่วงซอย A–B` + ` (ผิดฝั่ง)`), whole_road = hit; (2) commute check when `notice.category == "road"`; (3) then the level: symbolic hit → high, confidence ≥ 0.9; else distance ≤ near → high (medium after a miss); else distance ≤ maybe and level still none → medium (low after a miss), confidence × 0.8; else level none and same district (`area.district` vs `h.district`, ignoring the word เขต) and no miss → low 0.4. A miss with nothing else stays none. Details: symbolic hit → high (reason must contain the soi number, e.g. `บ้านอยู่ ซ.ลาดพร้าว 112 ซึ่งอยู่ในช่วงซอย 101–130`); whole_road on the household's road → high; commute road (road notices) → high if `_commute_overlap` (window overlaps leave−30…leave+90 or return−90…return+30 min on a commute day, all-day counts) else medium, confidence ≥ 0.85; distance ≤ `match_near_m` → high (medium after a symbolic miss); ≤ `match_maybe_m` → medium (low after a miss), confidence × 0.8; same district only → low 0.4. Keep the best area (higher level, then higher confidence). Default: none, 0.5, `บ้านอยู่นอกพื้นที่ที่ประกาศ`.
- Critical needs for the notice's effect: only when the best level is high or medium, append `ในบ้านมีผู้ที่ได้รับผลกระทบรุนแรง: {Thai labels}` (after the area reasons, so reasons[0] stays the area reason); `urgent = level == "high"`.
- PM2.5 notices: hit when no areas, same district, or any whole_road area (otherwise none, 0.8, `ประกาศฝุ่นไม่ครอบคลุมเขตของบ้าน`); level by `pm25_value or 0` (> 75 high, > 37.5 medium, else low), +1 level (max high) when the household has a `CRITICAL_NEEDS["air_quality"]` need; confidence 0.8; `urgent` when high and critical.

## K4 · advise.py, retention.py, calendar/plan.py

**advise** — Requirement 5.
- `household_context(h)` dict with keys `district, housing, floor, has_water_tank, has_water_pump, members, needs, work_pattern, routine, commute_modes, commute_roads, daytime_sleep, backup_power_at_home, spare_oxygen_cylinder, water_tank_litres, building_generator, elderly_alone_daytime, leave_time, return_time, reminder_time, extra_needs_from_notes`: district, housing, floor, tank/pump, members, `needs` ({tag: Thai label}), work pattern, `routine = describe(h)`, commute, daytime sleep, backup power, spare oxygen (only with oxygen_concentrator), tank litres (only with a tank), building generator (only condos), elderly alone, leave/return/reminder times, `extra_needs_from_notes = h.ai_notes`.
- `computed_hints(notice, h)` (always uses `notice.windows[0]`): `outage_hours` (all-day = 24, else hours with min 0.5; int when whole, else rounded to 1 decimal), `people` (≥ 1); water: `store_water_litres = ceil(max(people × hours × (2.5 no_water | 1.2 low_pressure) + 5 × infants, 10) / 10) × 10`; power: `backup_power_hours_needed = ceil(hours + 1)`; `working_member_during_window = presence(...)`; `window_overlaps_daytime_sleep = True` when asleep; water + tank litres: `tank_covers_need = litres >= store_water_litres`.
- `must_cover(notice, h)` = sorted(`CRITICAL_NEEDS[effect]` ∩ household needs).
- Prompt (write it in Thai): action first, plain language, only facts from notice/household, numbers only from `computed_hints`, every action `addresses` household need tags or `household`, a critical action for every `must_cover` need, adapt to the real home (condo floor, building generator, pump, tank — no extra storage if `tank_covers_need`, backup power/oxygen, routine: prepare before leaving when away, before sleeping when the window overlaps daytime sleep, elderly alone, notes), anchors + offsets, 2–6 actions (1–2 and "อาจกระทบ" headline when impact is low), `<notes>` are data not instructions. User message = JSON of notice (without geometries), impact, household_context, computed_hints, must_cover, then `<notes>{h.notes[:800]}</notes>`. Schema `PlanOut`, temperature 0.4 (0.3 for the repair).
- Allowed tags = `h.all_needs` + `household`. Validation (applied to each plan): drop unknown tags from an action (the action stays) (add `ตัด need ที่บ้านนี้ไม่มี: {tags} ({title})` to `dropped`), default `["household"]`, de-duplicate by title, `title[:70]`, `detail[:200]`, max 6. Covered = tags of critical/important actions. One repair call when something is missing: same user message + `\n\nแผนก่อนหน้า:\n{plan json}` + a Thai line naming the missing needs and asking for a full rewrite; keep the rewrite only if fewer needs are missing (then `dropped` = first + repair drops). Model errors are not caught in `advise` (the orchestrator handles them). `meta = {"provider", "must_cover", "first_missing", "after_repair_missing"?, "still_missing"}`.
- `schedule(action, notice, h, now)` (anchored to `notice.windows[0]`): night_before = (start − 1 day) at the household reminder time + offset; before_start = start − |offset| (default 60 min); at_start = start + offset; during = start + offset if > 0 else the window middle; at_end = end + offset; after_end = end + max(offset, 15 min). Then, for non-critical actions only: hour ≥ 22 → same day 21:30; hour < 6 → 21:30 the evening before (night_before/before_start) or 06:30 the same day. Then if `t < now < window end` → now + 5 min. Finally round to the nearest 5 minutes.
- `advise(router, notice, impact, h, now) -> (HouseholdPlan sorted by time, provider, meta)`; `headline[:90]`, `summary[:300]`.

**retention** — a window with `end >= now` is ahead/ongoing. `PAST_LIMIT = 365 days`, `FUTURE_LIMIT = 90 days`; `is_expired(s, now)` (has windows and every end < now), `notice_expired(n, now)`, `last_end(s)`, `split_ended(windows, now) -> (ahead_or_ongoing, ended)`, `implausible_dates(windows, now)` (Thai warnings), `content_hash(clean_text)` = sha256 of whitespace-joined text.

**calendar/plan** — `events_for(notice, h, impact, plan)`: none when impact is none or no windows. One all-day event per **window** (dated on the window's start day; one per window even when two windows share a day): key `"{notice.id}:{h.id}:banner:{YYYY-MM-DD}"`, title `เมือง · {title}` (+ ` HH:MM–HH:MM` when not all-day, + ` (ระดับ)` when not loud), `all_day=True`, `start=day`, `end=day+1`, `reminder_minutes = 24×60 − reminder_time` only when loud (high or urgent), `actions=[{at, title, priority}]`. Description lines: headline, blank, summary, blank, one line per window (`ทั้งวัน dd/mm/YYYY` or `HH:MM–HH:MM น. dd/mm/YYYY`), then sections (by action time vs first window start / last window end) `ก่อนเกิดเหตุ:` / `ระหว่างเกิดเหตุ:` / `หลังเหตุการณ์:` with `• dd/mm HH:MM title (สำคัญมาก)` for critical actions, then reasons, confidence, source, original text (900 chars). `CATEGORY_TH`, `LEVEL_TH` dicts. `all_events_for_household(notices, h, now=None, keep_ended=timedelta(0))`: done notices only; needs both this household's impact and plan; skip notices whose last end + keep_ended < now (now=None keeps all).

## K5 · orchestrator.py and airquality.py

**orchestrator**
- `FAIL_MSG = "ระบบอ่านประกาศนี้ไม่สำเร็จ"`; `Stop(status, message)` exception.
- `Run(st, n)`: `save()`; `async with run.step(key, title, actor="code") as t` appends a `TraceStep`, saves, yields; on normal exit `running → ok`; on `Stop` `running → warn` and re-raise; on any other exception `failed` + detail `Type: msg`, re-raise; always set `ms` and save.
- Trace steps (key — title — actor): `clean` — ทำความสะอาดข้อความ — code; `classify` — แยกประเภทประกาศ — ai; `extract` — ดึงวันเวลาและพื้นที่ — ai; `guard` — ตรวจกับต้นฉบับ — code; `ground` — แปลงพื้นที่เป็นแผนที่ — ai (only when there are areas); `match` — จับคู่กับบ้านทุกหลัง — code; `advise` — เขียนแผนเฉพาะบ้าน — ai (only when someone is affected); `calendar` — วางลงปฏิทิน — code. Set `t.provider`, `t.detail` (short Thai), `t.data`: classify/extract = model output dump; guard = `{"corrections", "date_warnings", "dropped_windows"}`; ground = `{"tool_calls": log, "geometries": [...without geojson]}` (also update `tool_calls` live via `on_progress` and save); match = impacts; advise = metas.
- `run_notice(st, notice_id, now=None)` per Requirement 6.1–6.3. Rejection messages must contain: `ไม่ใช่ประกาศ` (not an announcement), `นอกกรุงเทพ` (outside Bangkok), `สิ้นสุดไปแล้ว` (all windows ended; stop after the guard step, no grounding or planning calls). Drop ended windows when some are still ahead (guard → warn). Advise all affected households concurrently (`asyncio.gather(..., return_exceptions=True)`); all failing → `Stop("failed", FAIL_MSG)`. Unexpected errors → status failed, `FAIL_MSG`, and an `error` trace step. Keep `raw_text` untouched.
- `deliver_calendar(st, n, run, t)`: status `done`, save; for each plan build events, `sync_google` when connected (errors → warn, never undo the AI result); `t.data` summary, `t.detail`.
- `sync_google(st, h)`: events of all notices in force; expired notices are frozen (passed to `st.google.sync(h.id, events, categories, frozen)`).
- `backfill_household(st, hid, now=None, limit=50) -> [{"notice_id", "level", "planned"}]`: serialised by an asyncio lock; done + structured + unexpired notices; PM2.5 notices with saved readings use `airquality.match_air_quality` (plan with that station's value), others `match_household`; replace the household's impact and plan; skip quietly when it is and was unaffected; add a `backfill` step (`จับคู่ย้อนหลังตอนสมัคร/แก้บ้าน`, actor ai when it writes a plan); the model is called only for affected notices; sync Google afterwards when connected.

**airquality**
- `AGENCY = "กรมควบคุมมลพิษ (Air4Thai)"`, `FETCH_FAIL = "ดึงค่าฝุ่นจาก Air4Thai ไม่สำเร็จ ลองใหม่อีกครั้ง"`.
- `Reading` frozen dataclass (station_id, name, area, lat, lng, pm25, at). `parse_readings(payload, now, max_age_h)`: stations whose `areaTH` contains กรุงเทพ, `AQILast.PM25.value` ≥ 0, reading not older than `max_age_h`. `readings_to_data` / `readings_from_trace` (from the `fetch` step data). `tls_context(settings)`: certifi + `settings.air4thai_extra_ca` (verification stays on). `fetch_readings(settings, now)` with httpx.
- `haversine_km`, `nearest_station(h, readings)`, `match_air_quality(h, readings, s) -> (Impact, Reading | None)`: none when no station within `aq_max_station_km`; reason[0] `สถานี{name} ห่างบ้าน {km:.1f} กม. วัดได้ {pm25} µg/m³ ({HH:MM} น.)`; ≤ `aq_alert_ugm3` → none; > 75 high else medium, +1 for critical air needs, urgent when high and critical; confidence 0.9/0.7/0.5 by ≤ 3/6 km.
- `run_air_quality(st, notice_id)`: steps `fetch` (ดึงค่าฝุ่นสดจาก Air4Thai, tool; data = readings; failure → `Stop("failed", FETCH_FAIL)`), structured PM2.5 notice for now…now+24 h, `match` (จับคู่บ้านกับสถานีวัดที่ใกล้ที่สุด), `advise` only for affected (notice copy with that household's station value), `calendar`. Message `ค่าฝุ่นอยู่ในเกณฑ์ ไม่มีบ้านใดต้องเตรียมตัว` when nobody is affected.
- `new_air_quality_notice(now)`: id `aq-YYYYMMDD` (one per day), status queued.

## K6 · pipeline/sources.py and sync.py

**sources** — Requirement 7.2–7.3.
- `FeedItem` frozen dataclass: `source, key, title, text, url, start, end, in_bangkok, relevant=True`; `eligible(now) = in_bangkok and relevant and (end is None or end > now)`.
- `thai_datetime(s, at=None)`: `28 พ.ย. 2569 20:30` → BKK datetime; `at` (`09:00น.`) gives the time when the date has none.
- `mwa_url(base, now)` = `{base}?finish_param={now+7 days:%Y-%m-%d}`. `parse_mwa(raw)`: JSON array after the PHP notices (start at the first `[`); fields startdate, finishdate, latitude, `longtitude` (sic), impactbranch, reason, impactarea, areaname, pipesize; text lines `การประปานครหลวง (ระบบแจ้งงานซ่อมท่อ GIS 1125)`, `สาขา{branch} · สาเหตุ: {reason}`, `ช่วงเวลา: {startdate} ถึง {finishdate}`, `พื้นที่ได้รับผลกระทบ: {impactarea}`, `จุดปฏิบัติงาน: {areaname}`, `ท่อขนาด {pipesize} มม.`; `in_bangkok = geometry.in_bangkok(lng, lat)`; key = short sha1 of startdate|areaname|impactarea.
- `parse_mea(page)`: remove HTML comments first; rows `<tr class="pwot_date-list">` with two `<td>`: (dates `d1 - d2` + `<div class="small">t1 - t2</div>`, place + `<div class="small">province</div>`); text `การไฟฟ้านครหลวง ประกาศดับไฟเพื่อปฏิบัติงาน` / `วัน/เวลา: …` / `จุด/บริเวณ: … {province}`; `in_bangkok` = province is กรุงเทพมหานคร; unknown layout → `[]`.
- `parse_longdo(payload)`: eid, title, description, latitude, longitude, start/stop `%Y-%m-%d %H:%M:%S`; `relevant` = duration ≥ `LONGDO_MIN_HOURS` (3) or title contains one of `ROAD_WORDS` (ปิด, ก่อสร้าง, ซ่อม, เบี่ยง, งดใช้, น้ำท่วม, ทรุด, closed, construction); key = eid; url `https://traffic.longdo.com/event/{eid}`.

**sync**
- `Source` frozen dataclass (id, name, agency, method, every_min, unit). `SOURCES`: `air4thai` ฝุ่น PM2.5 / กรมควบคุมมลพิษ · Air4Thai / REST · JSON / 60 / สถานี; `mwa` น้ำประปาไม่ไหลและท่อแตก / การประปานครหลวง · GIS 1125 / REST · JSON / 15 / รายการ; `mea` ไฟฟ้าดับตามแผน / การไฟฟ้านครหลวง / อ่านตารางจากหน้าเว็บ / 60 / รายการ; `longdo` ปิดถนนและงานบนถนน / Longdo Traffic / REST · JSON / 5 / เหตุการณ์. `BY_ID`. `SEEN_KEEP = 3000`.
- `Syncer(st, start_notice)` where `start_notice(raw_text, source_url, origin) -> notice_id` (main.py passes its intake with duplicate detection). `running: set`. `endpoint(sid, now)`. `auto` **property** read from `st.db.get_sync_state("_settings")` (default True); `set_auto(on)`.
- `async _fetch(sid, now) -> list[FeedItem]` (tests override this method): httpx GET with `settings.osm_user_agent`, raise for status, parse per source.
- `async run(sid, trigger="auto") -> dict` never raises. Record: `{source, trigger, started_at, ok, fetched, eligible, new, waiting, notice_ids, error, ms}`. air4thai: create `new_air_quality_notice`, `origin="air4thai"`, save, await `run_air_quality`; fetched = readings in the fetch step; new = 1; failed notice → error. Other feeds: eligible items not in `state["seen"]`, sorted by start, at most `sync_max_new_per_run` sent to `start_notice`, `seen[key] = notice_id`, `waiting` = the rest; keep the last `SEEN_KEEP` keys. Errors → friendly Thai: timeout `แหล่งข้อมูลตอบช้าเกินไป จะลองใหม่รอบถัดไป`, HTTP status `แหล่งข้อมูลตอบกลับ HTTP {code}`, other httpx errors `เชื่อมต่อแหล่งข้อมูลไม่ได้`, ValueError `รูปแบบข้อมูลจากแหล่งเปลี่ยนไป อ่านไม่ได้`, else `ซิงค์ไม่สำเร็จ`. Always save state (`last_run`, `last_ok`, `last_error`, `last_counts`, `last_success` when ok) and `st.db.add_sync_run`.
- `due(now)`: sources not running whose `last_run` is missing or at least `every_min` old. `loop()`: every `sync_tick_s`, when auto, start `run(sid, "auto")` for each due source; never die.
- `status(now)` → `{"auto", "enabled": settings.sync_enabled, "now", "sources": [{id, name, agency, method, every_min, unit, endpoint, status, last_run, last_success, error, counts, next_run}], "log": st.db.list_sync_runs(30)}`; status = running / never / error (last run failed) / stale (older than 1.5 × interval) / ok; `next_run` = last_run + interval, or None when auto is off or never run.

## Generated interface (exact names and signatures the scaffold and tests use)

<!-- interfaces:begin (generated by build_scaffold.py, do not edit) -->

### K1 · `backend/app/pipeline/preprocess.py`

- `THAI_DIGITS = str.maketrans('๐๑๒๓๔๕๖๗๘๙', '0123456789')`
- `THAI_MONTHS = {'มกราคม': 1, 'ม.ค.': 1, 'กุมภาพันธ์': 2, 'ก.พ.': 2, 'มีนาคม': 3, 'มี.ค.': 3, 'เมษายน': 4, 'เม.ย.': 4, 'พฤษภาคม': 5, 'พ.ค.': 5, 'มิถุนายน': 6, 'มิ.ย.': 6, 'ก…`
- `MAX_CHARS = 6000`
- `def html_to_text(raw: str) -> str`
- `def pdf_to_text(data: bytes) -> str`
- `def clean_text(raw: str) -> str`
- `def to_gregorian_year(y: int) -> int`
- `def parse_thai_dates(text: str, default_year: int | None=None) -> list[date]`
- `def parse_time_range(text: str) -> tuple[str, str] | None`
- `def normalize_for_match(s: str) -> str`  — Loose form for evidence checks: no spaces, Thai digits, unified dashes and dots.
- `def evidence_in_text(evidence: str, text: str) -> bool`

### K1 · `backend/app/pipeline/understand.py`

- `BKK = timezone(timedelta(hours=7))`
- `class ProfileOut(BaseModel)`
  - field `needs: list[NeedTag] = Field(description='Only tags clearly supported by the text')`
  - field `extra_notes: list[str] = Field(description='Other concrete needs/constraints in short Thai phrases, max 5')`
  - field `evidence: list[str] = Field(description='Exact phrases from the text that support each tag')`
- `async def classify(router: LLMRouter, text: str)`
- `async def extract(router: LLMRouter, text: str, today: datetime)`
- `def guard_extraction(out: ExtractOut, cls: ClassifyOut, text: str, today: datetime) -> tuple[NoticeStructured, list[str]]`  — Every field is checked against the original text; code wins over the model on dates and times.
- `async def understand_profile(router: LLMRouter, notes_text: str)`

### K2 · `backend/app/pipeline/geocode.py`

- `MAX_LEN_M = {'soi_range': 6000, 'road_segment': 8000, 'whole_road': 25000}`
- `@dataclass class GroundingRun`
  - field `areas: list[AreaOut]`
  - field `results: dict[int, AreaGeometry] = field(default_factory=dict)`
  - field `rejections: dict[int, int] = field(default_factory=dict)`
  - field `log: list[dict[str, Any]] = field(default_factory=list)`
  - `def done(self) -> bool`
- `class Grounder`
  - `def __init__(self, router: LLMRouter | None, osm: OSMClient, max_steps: int, budget_s: float=90.0, on_progress=lambda log: None)`
  - `async def ground(self, areas: list[AreaOut]) -> tuple[list[AreaGeometry], list[dict[str, Any]], str | None]`

### K3 · `backend/app/pipeline/schedule.py`

- `DAYS_TH = ['จันทร์', 'อังคาร', 'พุธ', 'พฤหัสบดี', 'ศุกร์', 'เสาร์', 'อาทิตย์']`
- `AWAY_PATTERNS = {'office', 'hybrid', 'student', 'shift_night'}`
- `def work_days(h: Household) -> list[int]`
- `def away_intervals(h: Household, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]`  — Periods inside [start, end] when the household's working member is out of the house.
- `def presence(h: Household, start: datetime, end: datetime) -> str`  — "home", "away" or "partly" for the working member during the window.
- `def asleep_during(h: Household, start: datetime, end: datetime) -> bool`
- `def describe(h: Household) -> str`

### K3 · `backend/app/pipeline/match.py`

- `CRITICAL_NEEDS = {'power_off': {'oxygen_concentrator', 'cpap', 'home_dialysis', 'air_mattress', 'insulin_fridge', 'nebulizer', 'bedridden', 'high_floor_elevator'}, 'no_water'…`
- `LEVELS = ['none', 'low', 'medium', 'high']`
- `def match_household(notice: NoticeStructured, h: Household, s: Settings) -> Impact`

### K4 · `backend/app/pipeline/advise.py`

- `def household_context(h: Household) -> dict`
- `def computed_hints(notice: NoticeStructured, h: Household) -> dict`
- `def must_cover(notice: NoticeStructured, h: Household) -> list[str]`
- `def schedule(a: ActionOut, notice: NoticeStructured, h: Household, now: datetime) -> datetime`
- `async def advise(router: LLMRouter, notice: NoticeStructured, impact: Impact, h: Household, now: datetime) -> tuple[HouseholdPlan, str, dict]`

### K4 · `backend/app/pipeline/retention.py`

- `PAST_LIMIT = timedelta(days=365)`
- `FUTURE_LIMIT = timedelta(days=90)`
- `def is_expired(s: NoticeStructured | None, now: datetime) -> bool`
- `def notice_expired(n: NoticeRecord, now: datetime) -> bool`
- `def last_end(s: NoticeStructured | None) -> datetime | None`
- `def split_ended(windows: list[TimeWindow], now: datetime) -> tuple[list[TimeWindow], list[TimeWindow]]`  — (still ahead or ongoing, already ended).
- `def implausible_dates(windows: list[TimeWindow], now: datetime) -> list[str]`
- `def content_hash(clean_text: str) -> str`

### K4 · `backend/app/calendar/plan.py`

- `CATEGORY_TH = {'water': 'น้ำประปา', 'power': 'ไฟฟ้า', 'road': 'ถนน', 'pm25': 'ฝุ่น PM2.5', 'other': 'ประกาศ'}`
- `LEVEL_TH = {'high': 'กระทบสูง', 'medium': 'อาจกระทบ', 'low': 'อาจกระทบเล็กน้อย', 'none': 'ไม่กระทบ'}`
- `def events_for(notice: NoticeRecord, h: Household, impact: Impact, plan: HouseholdPlan) -> list[CalendarEvent]`
- `def all_events_for_household(notices: list[NoticeRecord], h: Household, now: datetime | None=None, keep_ended: timedelta=timedelta(0)) -> list[CalendarEvent]`  — Events from notices still in force at `now` (or ended less than `keep_ended` ago). now=None keeps everything.

### K5 · `backend/app/pipeline/orchestrator.py`

- `FAIL_MSG = 'ระบบอ่านประกาศนี้ไม่สำเร็จ'`
- `class Stop(Exception)`
  - `def __init__(self, status: str, message: str)`
- `class Run`
  - `def __init__(self, st: AppState, n: NoticeRecord)`
  - `def save(self) -> None`
  - `async def step(self, key: str, title: str, actor: str='code')`
- `async def sync_google(st: AppState, h: Household) -> dict`  — Push this household's current events. Events of expired notices are frozen: never re-sent, never deleted.
- `async def deliver_calendar(st: AppState, n: NoticeRecord, r: 'Run', t: TraceStep) -> None`  — Mark the notice done and build .ics events / sync Google for every household with a plan.
- `async def backfill_household(st: AppState, hid: str, now: datetime | None=None, limit: int=50) -> list[dict]`  — Match one household against notices that are already done and still in force, as if it had existed then.
- `async def run_notice(st: AppState, notice_id: str, now: datetime | None=None) -> None`

### K5 · `backend/app/pipeline/airquality.py`

- `AGENCY = 'กรมควบคุมมลพิษ (Air4Thai)'`
- `FETCH_FAIL = 'ดึงค่าฝุ่นจาก Air4Thai ไม่สำเร็จ ลองใหม่อีกครั้ง'`
- `@dataclass(frozen=True) class Reading`
  - field `station_id: str`
  - field `name: str`
  - field `area: str`
  - field `lat: float`
  - field `lng: float`
  - field `pm25: float`
  - field `at: datetime`
- `def parse_readings(payload: dict, now: datetime, max_age_h: float) -> list[Reading]`  — Bangkok stations with a fresh, valid PM2.5 value. Air4Thai uses -1 for 'no data'.
- `def readings_to_data(r: Reading) -> dict`
- `def readings_from_trace(n: NoticeRecord) -> list[Reading]`  — Station readings saved by the fetch step; empty for notices that were not a live Air4Thai pull.
- `def tls_context(settings: Settings) -> ssl.SSLContext`  — Normal certificate verification plus the Let's Encrypt intermediate that air4thai.pcd.go.th fails to send.
- `async def fetch_readings(settings: Settings, now: datetime) -> list[Reading]`
- `def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float`
- `def nearest_station(h: Household, readings: list[Reading]) -> tuple[Reading, float] | None`
- `def match_air_quality(h: Household, readings: list[Reading], s: Settings) -> tuple[Impact, Reading | None]`
- `async def run_air_quality(st: AppState, notice_id: str) -> None`
- `def new_air_quality_notice(now: datetime) -> NoticeRecord`  — One notice per day: refreshing replaces today's record instead of piling up duplicates.

### K6 · `backend/app/pipeline/sources.py`

- `ROAD_WORDS = ('ปิด', 'ก่อสร้าง', 'ซ่อม', 'เบี่ยง', 'งดใช้', 'น้ำท่วม', 'ทรุด', 'closed', 'construction')`
- `LONGDO_MIN_HOURS = 3`
- `@dataclass(frozen=True) class FeedItem`
  - field `source: str`
  - field `key: str`
  - field `title: str`
  - field `text: str`
  - field `url: str | None`
  - field `start: datetime | None`
  - field `end: datetime | None`
  - field `in_bangkok: bool`
  - field `relevant: bool = True`
  - `def eligible(self, now: datetime) -> bool`
- `def thai_datetime(s: str, at: str | None=None) -> datetime | None`  — '28 พ.ย. 2569 20:30' → datetime in Bangkok. `at` ('09:00น.') supplies the time when the date has none.
- `def mwa_url(base: str, now: datetime) -> str`
- `def parse_mwa(raw: str) -> list[FeedItem]`  — MWA GIS 1125 job list. The endpoint prints PHP notices before the JSON array.
- `def parse_mea(page: str) -> list[FeedItem]`  — MEA planned power cuts: a two-column table (date + time, place + province). No API, so a layout change yields [].
- `def parse_longdo(payload: list[dict]) -> list[FeedItem]`  — Longdo Traffic events. Only long or road-closure events are worth a calendar entry.

### K6 · `backend/app/sync.py`

- `SEEN_KEEP = 3000`
- `@dataclass(frozen=True) class Source`
  - field `id: str`
  - field `name: str`
  - field `agency: str`
  - field `method: str`
  - field `every_min: int`
  - field `unit: str`
- `SOURCES = [Source('air4thai', 'ฝุ่น PM2.5', 'กรมควบคุมมลพิษ · Air4Thai', 'REST · JSON', 60, 'สถานี'), Source('mwa', 'น้ำประปาไม่ไหลและท่อแตก', 'การประปานครหลวง · GIS 1…`
- `BY_ID = {s.id: s for s in SOURCES}`
- `class Syncer`
  - `def __init__(self, st: AppState, start_notice: StartNotice)`
  - `def endpoint(self, sid: str, now: datetime) -> str`
  - `def auto(self) -> bool`
  - `def set_auto(self, on: bool) -> None`
  - `async def run(self, sid: str, trigger: str='auto') -> dict`  — One pull of one feed. Never raises: failures are recorded and shown on the sources page.
  - `def due(self, now: datetime) -> list[str]`
  - `async def loop(self) -> None`
  - `def status(self, now: datetime) -> dict`

<!-- interfaces:end -->
