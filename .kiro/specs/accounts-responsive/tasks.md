# Tasks: accounts-responsive

Spec: `requirements.md` + `design.md` (design wins where they differ, see its Decisions table).
Each task = one Kiro chat = one commit by a human. New tests go in new files; existing tests are not edited.
Responsive work first (agreed), accounts after. Backend check: `cd backend && .venv/bin/python -m pytest -q`.
Frontend check: `cd frontend && npx tsc --noEmit && npx eslint .` plus screenshots at 360/390/768/1024/1440.

Scaffold edits this spec needs (team approval required before starting the task that touches them):
`AppShell.tsx`, `ui.tsx`, `HouseholdForm.tsx`, `LocationPicker.tsx`, `app/**/page.tsx`, `lib/api.ts`, `lib/auth.ts`,
`next.config.ts`, `db.py`, `models.py`, `auth.py`, `main.py`, `config.py`, `logredact.py`.

## Phase 1: Responsive UI (frontend only, no API change)

- [x] R1. Shell and widths
  - AppShell: full-width header, top nav in the red header from `md`, bottom tab bar below `md`, padding per breakpoint
  - Width per route in AppShell (`WIDE_PAGES`, 1120px); every other page keeps 640px. R2/R3/R5 add their route
    to `WIDE_PAGES` in the same change that gives the page columns, so no page stretches a one-column layout
  - Removed `truncate` on feed headlines; chips get vertical padding so wrapped labels fit; 44px brand link and summary
  - Status: `tsc` and `eslint` clean; Playwright at 360/390/768/1024/1440 on `/`, `/notices`, `/households`,
    `/households/new`: no horizontal overflow, top nav only from 768, bottom bar only below 768
- [x] R2. Today view two columns + BottomSheet
  - `components/BottomSheet.tsx` on `<dialog>` (focus stays inside, Esc, tap outside, drag down, page scroll locked),
    `animate-sheet-up` switched off under `prefers-reduced-motion`
  - `components/FeedDetail.tsx` (what happens, PlanSheet, agency advice, full-notice link, source) and
    `components/WeekAgenda.tsx` (7 days incl. quiet days, then later days; loading/error never claim silence)
  - `/`: below `lg` the tear calendar and list open the sheet (TearCalendar `onSelect`, household page still links);
    from `lg` agenda left, sticky detail right, selection in `?n=`; `/` added to `WIDE_PAGES`
  - Status: `tsc`, `eslint`, detector clean; Playwright at the five widths with a test-only mocked feed: no overflow,
    sheet opens and Esc closes it (scroll lock released), desktop pick updates the panel and `?n=`
- [ ] R3. Notices filters
  - Category / district / date filters, client-side; chip row + "ตัวกรอง" sheet below `lg`, sticky sidebar from `lg`
- [ ] R4. Household form layout
  - Address picker: full-height map + bottom panel on mobile, 60/40 split from `lg`
  - Sticky Back/Next below `md`, inline from `md`; one-line progress, current label only below `md`
  - Blocked on: uncommitted edits in `frontend/components/LocationPicker.tsx` (not from this spec) must be committed first
- [ ] R5. Households list and detail
  - List grid 1 / 2 (`md`) / 3 (`xl`); card shows member summary (upcoming count arrives in A2)
  - Detail two columns from `lg`; LineGroupBox in the right column

## Phase 2: Accounts (backend first, then frontend)

- [ ] A1. Data model and migration
  - `users`, `revoked_calendar_tokens`, rebuilt `households` with owner columns, CHECK, `calendar_token`, `last_seen_at`
  - Backup file before migrating, `pragma user_version`; `Household` gains the new optional fields
  - Tests: migration from an old db file
- [ ] A2. Caller resolution and ownership
  - `app/owner.py` (`Caller`, `caller`, `can_read`, `can_write`, stdlib HS256 verify), `owned_household` uses it
  - `POST /api/guest`, owner on create, 5-household cap, `GET /api/households` with `upcoming_7d`, `last_seen_at`
  - `POST /api/households/{id}/adopt`; `LEGACY_TOKEN_UNTIL` in config and `.env.example`
  - Tests: `test_owner.py`; whole suite green (existing token tests unchanged)
- [ ] A3. Calendar token
  - `GET /cal/{token}.ics`, 410 for revoked, old feed URL reads `calendar_token`, rotate endpoint
  - Tests: `test_calendar_token.py`
- [ ] A4. Account endpoints
  - `POST/GET/DELETE /api/account`, `POST /api/account/claim` (one transaction, cap, cookie cleared)
  - Tests: `test_accounts.py`
- [ ] A5. Auth.js and the JWT bridge
  - `next-auth@5` Google provider (`openid email profile`), `/api/session/token`, Bearer in `lib/api.ts`
  - `next.config.ts` beforeFiles rewrite for `/api/auth/google/callback`, `/cal/:path*` rewrite
  - `.env.example`: `AUTH_SECRET`, `AUTH_URL`, `AUTH_JWT_SECRET`; redirect URIs for localhost and bkk.jeammm.com
  - Live: sign in on localhost, Google Calendar connect still works
- [ ] A6. Landing, privacy, account UI
  - `/` landing vs today view, `components/Landing.tsx` with "ตัวอย่าง" preview, `/privacy`
  - Header account menu, sign out, delete account confirm, 401 → landing message
  - Guest banner (7-day dismiss), claim toast, `localStorage` households adopted once
  - "สร้างลิงก์ปฏิทินใหม่" on the household page
  - README "Data disclosure": the landing preview is static illustrative copy
