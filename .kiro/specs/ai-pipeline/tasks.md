# Implementation Plan — AI pipeline

Run tests from `backend/` with `.venv/bin/python -m pytest -q <files>`. Tests use the fake LLM and a stub OSM, no network.
Each task = one Kiro chat = one commit. Do not edit scaffold files or tests; if a test looks wrong, say so instead.

- [x] K1. Text cleaning, classify, extract and evidence guard
  - Create `backend/app/pipeline/preprocess.py` and `backend/app/pipeline/understand.py` (design § K1)
  - Write the classify and extract system prompts in Thai from Requirement 2
  - Tests: `tests/test_preprocess.py tests/test_guard.py tests/test_llm.py`
  - Live: `pbpaste | (cd backend && .venv/bin/python ../_reference/.kit/tools/checkpoint.py)` after copying a current MWA/MEA notice
  - _Requirements: 1.1–1.5, 2.1–2.7_

- [x] K2. Map grounding agent with OSM tools and code validators
  - Create `backend/app/pipeline/geocode.py` (design § K2): tools, `Grounder`, validators, time budget, progress log
  - Write the agent's system prompt in Thai from Requirement 3
  - Check: `cd backend && .venv/bin/python -c "import app.pipeline.geocode"` (end-to-end tests come in K5)
  - Live: `cd backend && .venv/bin/python ../_reference/.kit/scaffold/tools/ground_check.py`
  - _Requirements: 3.1–3.5_

- [x] K3. Routine and code-decided matching
  - Create `backend/app/pipeline/schedule.py` and `backend/app/pipeline/match.py` (design § K3)
  - Tests: `tests/test_match.py`
  - _Requirements: 4.1–4.7_

- [x] K4. Personalised plan, retention rules and calendar banners
  - Create `backend/app/pipeline/advise.py`, `backend/app/pipeline/retention.py`, `backend/app/calendar/plan.py` (design § K4)
  - Write the plan system prompt in Thai from Requirement 5.1
  - Tests: `tests/test_advise_calendar.py`
  - _Requirements: 5.1–5.6_

- [x] K5. Orchestrator with trace, backfill and Air4Thai
  - Create `backend/app/pipeline/orchestrator.py` and `backend/app/pipeline/airquality.py` (design § K5)
  - Tests: `tests/test_pipeline.py tests/test_retention.py tests/test_backfill.py tests/test_airquality.py -k 'not duplicate'`
  - (`-k 'not duplicate'` skips the duplicate-intake API test, which needs `app.main` and runs in K6)
  - _Requirements: 6.1–6.5_

- [x] K6. Live feed parsers and sync
  - Create `backend/app/pipeline/sources.py` and `backend/app/sync.py` (design § K6)
  - Tests: the whole suite `tests/` (API, dashboard and schedule tests import `app.main`, which needs every module)
  - _Requirements: 7.1–7.4_

- [x] K7. End-to-end check on the running app
  - Start backend (`cd backend && .venv/bin/uvicorn app.main:app --port 8000`) and frontend (`cd frontend && npm run dev`)
  - Paste a current real notice in `/admin/notices/new`, watch the 8-step trace, create a household on the notice's road, see its plan
  - Open `/admin/sources`: all four feeds sync; fix any error the trace or the sources page shows
  - _Requirements: all_
  - Status 2026-11-30: pytest 95/95, `tsc` and `eslint` clean; backend and frontend start without errors;
    Air4Thai, Longdo and MWA feeds sync and reach Gemini (200 OK). MEA: `ConnectTimeout` from the local network
    (site unreachable by curl too), not a code error. Manual paste-notice + household check to be done on the deployed app.

## Extended requirement: LINE family group alerts (`docs/line/line-group.md`)

Built in FastAPI (no NestJS). SQLite has no `FOR UPDATE SKIP LOCKED`: an atomic `pending → sending` claim plus the
LINE `X-Line-Retry-Key` stop double sends. No DEMO_MODE. Scaffold edits approved by the team: config.py, models.py,
db.py, state.py, main.py, orchestrator.py, HouseholdForm.tsx, the household page, api.ts.

- [x] L1. DB, settings fields, pair-code and status endpoints
  - Household fields: `morning_reminder_time` 07:00, `quiet_start` 22:00, `quiet_end` 06:00, `elder_call_name` ""; `reminder_time` stays the night-before time
  - Tables `line_pair_codes`, `line_groups`, `line_members`, `line_alerts` (unique household + notice + kind; times stored in UTC)
  - `POST /api/households/{id}/line/pair-code`, `GET /api/households/{id}/line/status` (household token, else 404)
- [x] L2. Webhook and group pairing: `POST /api/line/webhook` (also `/line/webhook`); x-line-signature checked on the raw body, 401 if wrong, 200 at once, events handled in the background
- [x] L3. Message builders `app/line/messages.py`, send-time rules `app/line/schedule.py`, alerts created by the calendar step and backfill, sender every `LINE_DISPATCH_TICK_S`, unsent alerts rescheduled when settings change
- [x] L4. Household page box "แจ้งเตือนในกลุ่ม LINE ครอบครัว" (`components/LineGroupBox.tsx`) and the new fields in the form
  - Tests: `tests/test_line.py` and the whole suite; `cd frontend && npx tsc --noEmit && npx eslint .`
  - Live: set `LINE_*` in `.env`, point the webhook at the public URL, invite the bot to a group, type the code
- [x] L5. Admin demo trigger "ส่งแจ้งเตือน LINE ตอนนี้" on `/admin`: `POST /api/admin/line/send-now` (admin token) sends the
  next waiting alert of every household + notice at once (same claim + retry key as the scheduled sender, so no double send)

## Extended requirement: accounts, guest mode and responsive UI

Tracked in its own spec: `.kiro/specs/accounts-responsive/` (requirements, design, tasks R1–R5 then A1–A6).
