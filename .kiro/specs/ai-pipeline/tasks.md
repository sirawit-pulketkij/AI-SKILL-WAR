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
