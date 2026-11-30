# Design: Landing, Google sign-in / Guest, Account-owned households, Responsive UI

Requirements: `requirements.md` in this folder. This design adapts them to the code on `main` at `003fff7`
(AI pipeline K1–K7 and LINE family group alerts L1–L4). Where the requirements and the repo disagree, this file wins
and the reason is given in "Decisions".

## Decisions (agreed or proposed)

| # | Requirement says | This design does | Why | Status |
|---|---|---|---|---|
| D1 | Postgres, `uuid`, `timestamptz` | SQLite (`app/db.py` only). Owner and token columns become real columns on `households`; times are UTC ISO text like the LINE tables | The whole backend and test suite run on SQLite | agreed |
| D2 | Routes `/today`, `/announcements`, `/start` | Keep `/`, `/notices`, `/households/new`. `/` shows the landing page or the today view (no redirect) | Fewer moving parts, no broken links | agreed |
| D3 | Guests "get push notifications"; per-household "push" setting | No Web Push. The non-calendar alert channel is the LINE family group (already built). Settings per household = reminder times, quiet hours, calendar choice, LINE group | Web Push needs a service worker, VAPID keys and a sender; LINE already does this job | proposed |
| D4 | `household_id` is a UUID | Keep the current 10-hex id (`uuid4().hex[:10]`) | Access is decided by ownership, so the id does not need to be secret; changing ids breaks LINE alerts, Google deliveries and saved links | proposed |
| D5 | New `nickname` field | Use the existing `name` field as the nickname (already required, 1–60 chars, shown everywhere) | Same meaning, no migration of the form | proposed |
| D6 | `/announcements` is a public list of all notices | `/notices` stays "notices that affect my households". Filters apply to that list | A public list of every notice contradicts "silence is the default" and needs a new unauthenticated endpoint; today `/api/notices` is admin-only | proposed |
| D7 | Legacy secret link read-only for 30 days, existing rows get a random guest owner | Existing rows get a random guest owner (as specified). Holding the household token lets the caller **adopt** the household into their own guest id or account (`POST /api/households/{id}/adopt`). Until `LEGACY_TOKEN_UNTIL` the token also keeps full read/write access | Households saved on phones today would otherwise turn read-only on the day of the demo, and the existing tests (`test_api_households.py`, `test_line.py`) write with `X-Household-Token` and must not be edited | proposed |
| D8 | Auth: shared-secret JWT or Google ID token | Shared-secret HS256 JWT minted by Next.js, see "Auth" | Google ID tokens expire after 1 h and Auth.js does not refresh them; HS256 needs no network call and no new Python dependency | proposed |
| D9 | Calendar token = secret in the `.ics` URL | `ics_token` is split: `ics_token` keeps being the legacy access token, new `calendar_token` is the feed secret. Migration copies `ics_token` into `calendar_token` so every subscribed calendar keeps working | Today the same token both reads the feed and edits the household, so anyone with the calendar URL can edit the household. Rotating must not lock the owner out | proposed |

## Architecture

```
Browser ── Next.js 16 (:3000) ─┬─ app/api/auth/[...nextauth]   Auth.js v5, Google provider (openid email profile)
                               ├─ app/api/session/token         mints a 10-min HS256 JWT from the Auth.js session
                               ├─ rewrite beforeFiles /api/auth/google/callback → backend (Google Calendar connect)
                               └─ rewrite afterFiles  /api/:path*, /cal/:path*  → FastAPI (:8000)
FastAPI ── app/owner.py  resolves the caller: admin | user (Bearer JWT) | guest (guest_id cookie) | legacy token
        ── app/db.py     users, households (owner columns), revoked_calendar_tokens
```

Route collision: Auth.js needs the catch-all `/api/auth/[...nextauth]`, and requirement 2.10 fixes the callback at
`/api/auth/callback/google`. The backend already owns `/api/auth/google/callback` for the Google Calendar connection.
Next.js `rewrites()` returns `{ beforeFiles: [that one path → backend], afterFiles: [the existing /api rule, /cal] }`,
so the calendar callback reaches FastAPI before the Auth.js route can catch it. The Google Cloud console keeps both
redirect URIs. Check against `node_modules/next/dist/docs/` before writing `next.config.ts`.

Sign-in and the Google Calendar connection stay two separate grants: sign-in asks only `openid email profile`; the
calendar connection keeps asking `calendar.app.created` per household. One OAuth client may serve both.

## Auth

- Auth.js v5 (`next-auth@5`) with the Google provider, session strategy `jwt`, `AUTH_SECRET`, `AUTH_URL`.
  Confirm Next 16 support at install time; if it does not install cleanly, stop and report.
- `GET /api/session/token` (Next route handler): if there is a session, returns
  `{ token }` where token = HS256 JWT `{ sub: google_sub, email, name, aud: "citycal-api", iat, exp: iat + 600 }`
  signed with `AUTH_JWT_SECRET`; otherwise 401. `lib/api.ts` caches it and refreshes it a minute before `exp`.
- The frontend sends `Authorization: Bearer <jwt>` on every `/api/*` call when signed in.
- Backend `app/owner.py` verifies with the standard library (`hmac`, `hashlib`, `base64`, `json`): header `alg` must be
  `HS256`, signature compared with `hmac.compare_digest`, `exp` in the future (30 s leeway), `aud == "citycal-api"`.
  No new dependency.
- Bearer collision with admin: if the bearer equals `ADMIN_TOKEN` (constant-time) the caller is admin; otherwise it is
  treated as a user JWT. An invalid JWT is 401 on every route (requirement 2.5), even ones a guest could use.
- First valid JWT for a `sub` upserts `users` (`POST /api/account` is the explicit call, made right after sign-in).
- Secrets live only in `.env`. `.env.example` gains `AUTH_SECRET`, `AUTH_URL`, `AUTH_JWT_SECRET` (frontend and backend
  read the same value) and `LEGACY_TOKEN_UNTIL`. `GOOGLE_CLIENT_ID/SECRET` already exist.
- Logs: `logredact.py` must redact `Authorization` and the `guest_id` cookie (check, extend if missing).

## Guest

- `POST /api/guest` (backend, same origin through the rewrite): if the request has no valid `guest_id` cookie, sets one:
  `uuid4()`, `HttpOnly`, `SameSite=Lax`, `Max-Age=15552000` (180 days), `Path=/`, `Secure` when `APP_ENV=production`
  (Safari drops Secure cookies on `http://localhost`). Returns `{ guest: true, households: n }`.
- Nothing else about a guest is stored. LINE member ids/display names exist only when the family pairs a group and are
  named in the privacy notice.
- Banner "เก็บบ้านนี้ไว้ในบัญชี Google เพื่อเปิดจากเครื่องอื่นได้" on `/` (today view) and household pages; dismissal
  stored in `localStorage` with a timestamp, hidden for 7 days.

## Ownership and authorization

`app/owner.py`:

```python
@dataclass(frozen=True)
class Caller:
    admin: bool
    user_id: str | None
    guest_id: str | None
    household_token: str | None

def caller(request: Request, settings: Settings, db: Database) -> Caller        # raises 401 on a bad JWT
def can_read(c: Caller, h: Household, now: datetime, settings: Settings) -> bool
def can_write(c: Caller, h: Household, now: datetime, settings: Settings) -> bool
```

- Owner match: `h.owner_user_id == c.user_id` or `h.owner_guest_id == c.guest_id`.
- Legacy: `owns(c.household_token, h.ics_token)` grants read and write until `LEGACY_TOKEN_UNTIL` (D7), read only
  after it, nothing after `LEGACY_TOKEN_UNTIL + 30 days`. Admin keeps full access.
- `owned_household()` in `main.py` keeps its name and signature and calls these, so the LINE pair-code/status endpoints,
  feed, events and Google endpoints pick up ownership without further edits. Every failure is 404 "ไม่พบบ้านนี้".
- `create_household` sets the owner from the caller: user, else guest; a caller with neither gets 401
  "กรุณาเลือกเข้าสู่ระบบหรือลองใช้แบบไม่ต้องสมัครก่อน". Admin-created households (tests) get a fresh guest owner.
  Maximum 5 per owner → 409 "บัญชีนี้มีบ้านครบ 5 หลังแล้ว".
- `GET /api/households` (new): the caller's households with `name`, district, subdistrict if known, member summary,
  `upcoming_7d` (count of calendar days with events in the next 7 days, from `all_events_for_household`).
- `last_seen_at` is updated (at most once per hour per household) on any owner read and on every calendar feed fetch.
  Cleanup of guest households idle for 180 days is a TODO comment plus `Database.idle_guest_households(before)`.

## Claim and adopt

- `POST /api/account/claim` (user JWT + guest cookie): one SQLite transaction
  `update households set owner_user_id = ?, owner_guest_id = null where owner_guest_id = ?`, capped so the user ends
  with at most 5 (the rest stay with the guest and the response says how many). Clears the cookie (`Max-Age=0`).
  Returns `{ moved: n }`; the frontend shows "ย้ายบ้าน N หลังเข้าบัญชีแล้ว". Tokens are not touched.
- `POST /api/households/{id}/adopt` (household token + user or guest): moves that household to the caller.
  Used by `/households/open` and by a one-time migration on the device: households saved in `localStorage` are adopted
  into the new guest id or the account, then `localStorage` keeps only ids.

## Account

- `GET /api/account` → `{ display_name, email }`; header shows the first word of `display_name` and its first letter
  in a circle (no Google photo). Menu: "บ้านของฉัน", "ออกจากระบบ", "ลบบัญชี".
- Sign out: Auth.js `signOut()`, drop the cached JWT, go to `/` (landing).
- `DELETE /api/account` (after a confirm dialog): for each owned household add its `calendar_token` to
  `revoked_calendar_tokens`, call `db.delete_household` (already removes Google credentials, deliveries and LINE data),
  then delete the user row. One transaction. Then sign out.

## Calendar feed

- New `GET /cal/{calendar_token}.ics`: public, looked up by the indexed `calendar_token` column; a revoked token → 410
  "ลิงก์ปฏิทินนี้ถูกยกเลิกแล้ว"; unknown → 404. The old `/api/households/{hid}/calendar.ics?token=` keeps working and
  compares against `calendar_token`.
- `POST /api/households/{id}/calendar-token` (owner write): new `secrets.token_urlsafe(16)`, old one revoked.
  Household page button "สร้างลิงก์ปฏิทินใหม่" with a confirm that explains the old subscription stops.

## Data model (SQLite)

```sql
create table if not exists users (
  id text primary key, google_sub text unique not null, email text not null, display_name text,
  created_at text not null, last_seen_at text
);
create table if not exists revoked_calendar_tokens (token text primary key, revoked_at text not null);
-- households is rebuilt once (SQLite cannot add a CHECK with ALTER TABLE):
create table households (
  id text primary key, body text not null,
  owner_user_id text references users(id) on delete cascade, owner_guest_id text,
  calendar_token text unique, last_seen_at text,
  check ((owner_user_id is not null) + (owner_guest_id is not null) = 1)
);
create index if not exists households_owner_user on households(owner_user_id);
create index if not exists households_owner_guest on households(owner_guest_id);
```

Migration in `Database.__init__`, guarded by `pragma user_version`: copy the db file to `<name>.bak-<timestamp>` first,
then rebuild `households` inside one transaction, giving each row `owner_guest_id = uuid4()` and
`calendar_token = body.ics_token`. `Household` gains `owner_user_id`, `owner_guest_id`, `calendar_token`,
`last_seen_at` (optional, not in `HouseholdIn`); `_public()` drops `owner_*` from responses and returns
`calendar_token` only to owners. `PRAGMA foreign_keys = ON`.

## Responsive UI

Tailwind v4 breakpoints only: `sm` 640, `md` 768, `lg` 1024, `xl` 1280. Custom media queries only inside the map.

- **AppShell**: the shell stops capping width. Header band full width; inner row `max-w-[1120px]`. Below `md`, the
  bottom tab bar (unchanged, 60px targets). From `md`, the bottom bar is hidden and the same three tabs sit in the red
  header as 44px links (active = white underline + bold, not colour alone), with the account menu on the right.
  `main` bottom padding drops from `pb-28` to `pb-12` at `md`.
- **Widths**: `AppShell` sets `main` to 640px, or 1120px for routes in `WIDE_PAGES`. Wide (once laid out): today,
  notices, households list, household detail. 640px: new/edit household, open, privacy, the single notice plan page
  (a reading column), admin.
- **Today view (`/`)**: below `lg`, today's tear calendar and the list; tapping an item opens `BottomSheet` with the
  plan. From `lg`, `grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-8`: left = week agenda (7 days from today, grouped
  by day, DaySheet `md`), right = sticky detail panel (PlanSheet: what happens, what to do, source link). First item
  selected by default; selection in `?n=<notice id>` so it survives reload.
- **BottomSheet** (`components/BottomSheet.tsx`): `role="dialog"`, `aria-modal`, focus trap, Esc and backdrop close,
  drag handle, `max-h-[85dvh]`, safe-area padding, slide-up via `motion-safe:` only.
- **Notices (`/notices`)**: filters = category, district (from the user's households), date range (7 / 30 days).
  Below `lg`: a horizontally scrolling chip row (category) plus a "ตัวกรอง" button that opens BottomSheet with all
  filters. From `lg`: `grid-cols-[240px_minmax(0,1fr)]`, filters in a sticky left sidebar. Filtering is client-side.
- **Households list**: `grid gap-3 md:grid-cols-2 xl:grid-cols-3`; card = name, แขวง/เขต, member summary
  (e.g. "ผู้ใหญ่ 2 · ผู้สูงอายุ 1 · ทารก 1"), "อีก 7 วันมี N เรื่อง" from `upcoming_7d`.
- **Household form**: step 1 address picker below `lg` = full-height map (`h-[calc(100dvh-…)]`) with the fixed centre
  pin, search on top, details in a bottom panel; from `lg` = `grid-cols-[3fr_2fr]` map left 60%, search and address
  right 40%. Steps 2–5: Back/Next `sticky bottom-0` with safe-area padding below `md` (above the tab bar),
  inline from `md`. Progress: all five labels on one line from `md`; below `md`, the bar plus "ขั้น 2/5 · คนในบ้าน".
  `whitespace-nowrap` on labels.
- **Household detail**: from `lg`, two columns: left = tear calendar and feed, right = settings, calendar link, LINE
  group box, Google, danger zone.
- **Everywhere**: 44×44 minimum targets, chips `flex-wrap`, no `truncate` on meaningful labels (today `truncate` is used
  on feed headlines in `app/page.tsx` and `households/[id]/page.tsx`; replace with wrapping + `line-clamp-2` only where
  the full text is one tap away), no emoji, lucide icons, selected chip = red border + `bg-red-wash`, no check mark.
  `prefers-reduced-motion`: sheet/slide animations are `motion-safe:` only.
- **Verification**: `impeccable shot` (or Playwright) at 360, 390, 768, 1024, 1440 for `/`, `/notices`, `/households`,
  `/households/new`, `/households/{id}`, checking `document.documentElement.scrollWidth <= innerWidth`.

## Landing and privacy

- `/` decides on the client: signed in, or guest cookie with ≥1 household (`POST /api/guest` returns the count) →
  today view; otherwise landing. While deciding, a neutral skeleton (no flash of the landing for returning users).
- Landing (`components/Landing.tsx`): headline, subline, the three benefits with lucide icons, a static preview built
  from DaySheet with fixed illustrative text and a visible "ตัวอย่าง" label (static UI copy, not AI output; listed in
  README "Data disclosure"), data sources กฟน. กปน. กทม./AirBKK, two equal buttons, the guest trade-off line, privacy
  link. No API call except `POST /api/guest` on the guest button; no LLM, no external fetch, no map tiles.
- 401 from the API while signed in → sign out locally and show the landing with Callout "กรุณาเข้าสู่ระบบอีกครั้ง".
- `/privacy`: what is stored (account: Google id, email, name; household: location, members, health-related needs,
  routine; LINE: group id, member ids and display names when a group is paired; guest: one random id in a cookie), why,
  how long (guest 180 days idle), how to delete ("ลบบ้านนี้", "ลบบัญชี"), contact.

## LINE integration points

- Pair-code and status endpoints use `owned_household`, so they follow the new ownership rules with no change.
- The webhook is unaffected (it identifies households by pairing code, not by owner).
- Deleting a household or account already removes LINE pair codes, groups, members and alerts (`db.delete_household`).
- `LineGroupBox` moves to the right column of the household detail at `lg`.

## Testing

New test files only (`tests/test_owner.py`, `tests/test_accounts.py`, `tests/test_calendar_token.py`); existing
tests stay unchanged and must keep passing. Cover: JWT accept/reject (bad signature, `alg` not HS256, expired, wrong
`aud`), guest cookie attributes, 404 for a non-owner on every household route, 5-household cap, claim moves all and
keeps `calendar_token`, adopt with token, account delete → feed 410, rotate → old token 410, migration from a
pre-migration db file (backup created, every row has exactly one owner, `calendar_token == ics_token`).
Frontend: `npx tsc --noEmit && npx eslint .`, plus the screenshot check above.
