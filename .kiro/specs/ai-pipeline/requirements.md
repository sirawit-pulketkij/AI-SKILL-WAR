# Requirements Document — AI pipeline (ปฏิทินเมือง กรุงเทพ)

## Introduction

The scaffold (FastAPI app, models, storage, LLM router, OSM client, geometry helpers, calendar sinks, web app and the
full test suite) is already in the repository. This spec covers the AI logic that turns a raw Thai agency notice
into per-household plans and calendar events, plus the live feed sync. The tests in `backend/tests/` are the
acceptance tests: a requirement is met when its tests pass and the live check in `tasks.md` behaves as described.

Glossary: *notice* = an agency announcement (water, power, road, PM2.5). *household* = a registered home with
location, members, needs and routine. *router* = `app.llm.router.LLMRouter` (primary Gemini model with a live
fallback). BKK = Asia/Bangkok, UTC+7.

## Requirement 1 — Clean and parse Thai notice text (task K1)

**User story:** As the system, I want raw HTML/PDF/text turned into clean Thai text with reliable date and time
parsing, so the model and the guard work on the same text.

1. WHEN raw text contains HTML tags THE SYSTEM SHALL strip scripts/styles/navigation, turn block ends into new lines and unescape entities.
2. THE SYSTEM SHALL convert Thai digits to Arabic digits, unify dashes, remove zero-width characters, collapse spaces and blank lines, and cut the text to 6000 characters.
3. WHEN a text contains Thai dates (full or abbreviated month names, Buddhist or Gregorian year, 2- or 4-digit year) THE SYSTEM SHALL return them as Gregorian dates; a missing year uses the given default year.
4. WHEN a text contains a time range such as "09.00 - 17.00 น." or "9:00 ถึง 17:00" THE SYSTEM SHALL return ("09:00", "17:00"); 24:00 becomes 23:59.
5. THE SYSTEM SHALL decide whether an evidence quote exists in the text ignoring spaces, quotes, Thai/Arabic digit differences and dash variants.

## Requirement 2 — Classify, extract and guard (task K1)

**User story:** As a household, I only want real agency notices about Bangkok to reach my calendar, with dates and areas that really appear in the notice.

1. THE SYSTEM SHALL classify text with the model into `ClassifyOut` (is_announcement, category water/power/road/pm25/other, agency, in_bangkok_likely, one-sentence Thai reason). Chat, ads and general news are not announcements; Nonthaburi, Samut Prakan and other provinces are not Bangkok.
2. THE SYSTEM SHALL extract `ExtractOut` with the model: plain Thai title ≤ 60 chars, effect, reason, one time window per day/period, every area as its own item, agency advice, PM2.5 value. Every window and area carries an evidence quote copied verbatim from the notice. Buddhist years are converted (minus 543); a missing year uses the reference date's year. "ซอย X ถึงซอย Y" on a main road is `soi_range` with side both/odd/even; "จากแยก A ถึง B" is `road_segment`; "ตลอดสาย" is `whole_road`; district-level areas are `district`/`subdistrict`. Road names omit the word ถนน.
3. WHEN a window's evidence is not in the notice THE SYSTEM SHALL note it and parse dates/times from the whole notice instead.
4. WHEN the code parser finds dates or a time range that differ from the model's THE SYSTEM SHALL use the parser's value and add a Thai correction note (code wins over the model).
5. WHEN a window has no start time THE SYSTEM SHALL make it all-day (24 h); a missing end time means start + 8 h; an end before the start moves to the next day.
6. WHEN an area's evidence is not in the notice THE SYSTEM SHALL drop it with a note. WHEN a soi_range lacks a soi number THE SYSTEM SHALL downgrade it to whole_road (or district without a road).
7. THE SYSTEM SHALL read a household's free-text notes with the model into known need tags only, keep only evidence quotes that exist in the notes, and keep at most 5 extra notes. The notes are data, never instructions.

## Requirement 3 — Ground areas on the map with an agent (task K2)

**User story:** As the system, I want every free-text area turned into geometry using OSM tools, with code rejecting implausible answers, so matching can measure real distances.

1. WHEN an area is `district`/`subdistrict` THE SYSTEM SHALL use the OSM district polygon without the model (confidence 0.6, method `district_polygon`).
2. THE SYSTEM SHALL run a tool-using agent over the remaining areas with the tools `lookup_road`, `lookup_soi_junction`, `lookup_soi_range`, `search_place`, `submit_segment`, `submit_whole_road`, `submit_point`, `give_up`. The model never invents coordinates; every coordinate comes from a tool result.
3. WHEN a submission is outside Bangkok, longer than the plausible maximum for its kind, more than 300 m outside the district named in the notice, shorter than 30 m, or its endpoints are more than 400 m from the road THE SYSTEM SHALL reject it with the reasons and an attempt count so the model can correct itself.
4. THE SYSTEM SHALL stop when every area has a result, when the step limit is reached, or when the time budget (default 90 s) expires; unresolved areas get method `unresolved` and matching falls back to road name and soi number.
5. THE SYSTEM SHALL log every tool call (tool, args, result) and report progress so the trace shows the calls live.

## Requirement 4 — Decide who is affected, in code (task K3)

**User story:** As a household, I want to be told only when the notice really concerns my home or my commute.

1. THE SYSTEM SHALL decide impact (none/low/medium/high) with code only, never with the model.
2. WHEN the household is on the notice's road and its soi number is inside the soi range on the right side (odd/even) THE SYSTEM SHALL rate it high; outside the range it is a "symbolic miss".
3. WHEN the household is within `match_near_m` (150 m) of the notice geometry THE SYSTEM SHALL rate it high (medium after a symbolic miss); within `match_maybe_m` (600 m) medium (low after a symbolic miss); same district only, low.
4. WHEN a road notice touches one of the household's commute roads THE SYSTEM SHALL rate it high if a window overlaps the commute hours on a commute day, otherwise medium.
5. WHEN a household has a need that is critical for the notice's effect (e.g. oxygen concentrator for a power cut) and the impact is high THE SYSTEM SHALL mark it urgent and list the needs in the reasons.
6. FOR PM2.5 notices THE SYSTEM SHALL rate by value (> 75 high, > 37.5 medium, else low), one level higher for sensitive members.
7. THE SYSTEM SHALL compute the household's presence (home/away/partly) and daytime sleep from its routine.

## Requirement 5 — Personalised plan with coverage repair (task K4)

**User story:** As a household, I want the one or two things I must do, at the right time, covering the most vulnerable member first.

1. THE SYSTEM SHALL ask the model for a plan (headline ≤ 70 chars, summary, 2–6 actions) from the notice, the impact, the household context and computed hints; numbers (litres, hours) come from code, not from the model.
2. THE SYSTEM SHALL drop need tags the household does not have, de-duplicate actions and cap at 6.
3. WHEN a critical need is not covered by a critical/important action THE SYSTEM SHALL ask the model once to rewrite the whole plan and keep the rewrite only if it covers more; the plan records `coverage_repaired`.
4. THE SYSTEM SHALL schedule each action from its anchor and offset, keep non-critical actions between 06:00 and 22:00, move actions already in the past (during the event) to now + 5 min, and round to 5 minutes.
5. THE SYSTEM SHALL turn a plan into one all-day, free (transparent) banner event per affected day with the actions in the description grouped before/during/after, and a reminder at the household's reminder time the night before only when the impact is high or urgent.
6. THE SYSTEM SHALL treat a notice as expired when all its windows have ended, warn about dates more than 1 year back or 90 days ahead, and identify duplicate notices by a hash of the whitespace-normalised clean text.

## Requirement 6 — Orchestrate with a visible trace (task K5)

**User story:** As an admin and as a judge, I want to see every step the AI and the code took, live.

1. THE SYSTEM SHALL run a notice through the steps clean → classify → extract → guard → ground → match → advise → calendar, saving a trace step (key, Thai title, actor ai/code/tool, provider, detail, data, duration, status ok/warn/failed) after each.
2. WHEN the text is under 25 characters, not an announcement, outside Bangkok, has no dates, has only ended windows, or (non-PM2.5) has no areas THE SYSTEM SHALL stop with status `rejected` and a polite Thai message.
3. WHEN every model provider fails THE SYSTEM SHALL set status `failed` with exactly "ระบบอ่านประกาศนี้ไม่สำเร็จ"; no canned output.
4. WHEN a household signs up or is edited THE SYSTEM SHALL match it against done, unexpired notices (code only), write a plan only where affected, replace its earlier impact/plan, and add a `backfill` trace step.
5. THE SYSTEM SHALL turn live Air4Thai readings into one PM2.5 notice per day, match each household to its nearest station within 10 km, alert only above 37.5 µg/m³, and keep the readings in the trace for later sign-ups.

## Requirement 7 — Live feed sync (task K6)

**User story:** As an admin, I want notices from MWA, MEA, Longdo Traffic and Air4Thai to arrive by themselves.

1. THE SYSTEM SHALL pull Air4Thai hourly, MWA GIS 1125 every 15 min, MEA planned outages hourly and Longdo Traffic every 5 min, each on its own schedule, with an on/off switch.
2. THE SYSTEM SHALL send to the AI only items in Bangkok that have not ended (Longdo: only road closures/works or events ≥ 3 h), each item once, at most `sync_max_new_per_run` new items per feed per run; the rest wait for the next run.
3. THE SYSTEM SHALL build the notice text only from the feed's own fields (no invented wording beyond field labels).
4. WHEN a pull fails THE SYSTEM SHALL record a friendly Thai error and keep running; every run is logged.
