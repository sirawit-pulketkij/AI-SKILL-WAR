# Requirements: Landing, Google sign-in / Guest, Account-owned households, Responsive UI

> Spec for Kiro. Place at `.kiro/specs/accounts-responsive/requirements.md`.
> Product: ปฏิทินเมือง (City Calendar Bangkok), live at bkk.jeammm.com.
> Stack: Next.js (App Router, Tailwind) frontend + FastAPI backend + Postgres.
> UI text is Thai. Code, comments and identifiers are English.

## Introduction

Today the app opens straight into household setup. A household is reachable only through its secret link (`/households/{token}`). If the user loses the link, the household is lost too.

This spec adds four things:

1. A landing page that explains the product.
2. A choice between "Sign in with Google" and "Continue as guest".
3. Households owned by an account, so they can be opened on any device.
4. A responsive layout that works well on phones and on desktop browsers.

Guest mode must stay first-class. It keeps the demo fast and lets people try the app without giving any personal data.

## Glossary

- **User**: a signed-in Google account. We store `google_sub`, `email` and `display_name` only.
- **Guest**: a visitor who has not signed in. A guest is identified by an httpOnly cookie `guest_id` (a random UUID).
- **Household (บ้าน)**: one saved setup, with location, members, routine and alert settings. Owned by either a User or a Guest.
- **Calendar token**: the secret token in the subscribed `.ics` URL. One per household. It can be rotated.
- **Claim**: moving a guest's households to a User after the guest signs in.

---

## Requirement 1: Landing page

**User story:** As a first-time visitor, I want to understand what the app does in a few seconds and start right away, so that I don't have to read a lot or sign up first.

### Acceptance criteria

1. WHEN a visitor opens `/` without a session and without a guest cookie that owns households, THE SYSTEM SHALL show the landing page instead of the setup form.
2. THE landing page SHALL contain:
   - a headline: "ปฏิทินเมือง — รู้ก่อนว่าพรุ่งนี้บ้านคุณจะเจออะไร"
   - one short subline
   - 3 benefit items: อ่านประกาศราชการให้, เตือนเฉพาะที่กระทบบ้านคุณ, เข้าปฏิทินมือถือโดยไม่บล็อกตารางประชุม
   - a sample calendar preview, made as a static image or component and labelled "ตัวอย่าง"
   - the data sources: กฟน., กปน., กทม./AirBKK
3. THE landing page SHALL show two primary actions with equal visual weight:
   - "เข้าสู่ระบบด้วย Google"
   - "ลองใช้แบบไม่ต้องสมัคร"
4. UNDER the guest button, THE SYSTEM SHALL show one line explaining the trade-off: "ข้อมูลบ้านจะอยู่ในเครื่องนี้เท่านั้น สมัครภายหลังได้ ข้อมูลไม่หาย"
5. WHEN a signed-in user or a guest who already owns at least one household opens `/`, THE SYSTEM SHALL redirect to `/today`.
6. THE landing page SHALL load without calling the LLM or any external data source.
7. THE landing page SHALL show a link to the privacy notice (PDPA). The notice says what is stored, why, and how to delete it.

## Requirement 2: Sign in with Google

**User story:** As a resident, I want to sign in with my Google account, so that my households follow me across my phone and laptop.

### Acceptance criteria

1. THE SYSTEM SHALL support Google OAuth 2.0 / OpenID Connect sign-in.
   - Recommended: Auth.js (NextAuth v5) in Next.js with the Google provider.
2. THE SYSTEM SHALL request only the `openid email profile` scopes. It SHALL NOT request Calendar, Drive or contacts scopes.
3. WHEN Google sign-in succeeds, THE SYSTEM SHALL upsert a `users` row keyed by `google_sub`.
4. ON every request to FastAPI, THE frontend SHALL send the session as a Bearer JWT. THE backend SHALL verify the JWT signature, `exp` and `aud`, and SHALL resolve `user_id`.
   - The JWT is signed with a shared secret `AUTH_JWT_SECRET`, or is the Google ID token verified with Google's JWKS.
   - Pick one approach and document it in `design.md`.
5. IF verification fails, THE backend SHALL return 401. THE frontend SHALL then show the landing page with "กรุณาเข้าสู่ระบบอีกครั้ง".
6. THE header SHALL show the user's first name and avatar initial (not the Google photo), plus a menu with:
   - "บ้านของฉัน"
   - "ออกจากระบบ"
   - "ลบบัญชี"
7. WHEN the user chooses "ออกจากระบบ", THE SYSTEM SHALL clear the session and return to the landing page. Calendar subscriptions keep working, because the calendar token is independent of the session.
8. WHEN the user chooses "ลบบัญชี" and confirms, THE SYSTEM SHALL do all of the following:
   - delete the user
   - delete every household the user owns, including impacts and sensitive health fields
   - revoke all calendar tokens of those households (the feed returns 410 Gone)
9. Environment variables SHALL be added to `.env.example`:
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `AUTH_SECRET`
   - `AUTH_URL`
   - `AUTH_JWT_SECRET` (if a shared secret is used)
10. The OAuth redirect URIs SHALL include both `http://localhost:3000/api/auth/callback/google` and `https://bkk.jeammm.com/api/auth/callback/google`.

## Requirement 3: Guest mode

**User story:** As a cautious visitor, I want to use the app without signing in, so that I can try it before I decide to share my account.

### Acceptance criteria

1. WHEN the visitor chooses "ลองใช้แบบไม่ต้องสมัคร", THE SYSTEM SHALL do two things:
   - create a guest identity, a random UUID v4
   - store it in an httpOnly, Secure, SameSite=Lax cookie `guest_id` with a 180-day expiry
2. A guest SHALL be able to use every feature a user can:
   - create households
   - view today and announcements
   - subscribe to the calendar
   - get push notifications
3. THE SYSTEM SHALL show a slim, dismissible banner to guests on `/today` and on household pages: "เก็บบ้านนี้ไว้ในบัญชี Google เพื่อเปิดจากเครื่องอื่นได้" with a button "เข้าสู่ระบบ". The banner SHALL be dismissible for 7 days.
4. THE SYSTEM SHALL NOT store a guest's email or any identifier other than `guest_id`.
5. Guest households with no activity for 180 days SHALL be eligible for cleanup. Activity means no page view and no calendar fetch.
   - The cleanup job can be a TODO for the hackathon, but the field `last_seen_at` SHALL exist.

## Requirement 4: Households belong to an account

**User story:** As a signed-in user, I want every household I create to be saved to my account, so that I can see and manage them all in one place on any device.

### Acceptance criteria

1. Every household SHALL have exactly one owner, either `owner_user_id` or `owner_guest_id`.
   - Enforce this with a CHECK constraint: exactly one of the two is NOT NULL.
2. WHEN a signed-in user creates a household, THE SYSTEM SHALL set `owner_user_id`.
3. WHEN a guest creates a household, THE SYSTEM SHALL set `owner_guest_id`.
4. A user or guest SHALL be able to own multiple households, up to 5. Each household has a nickname, for example "บ้าน", "บ้านพ่อแม่" or "คอนโด". THE SYSTEM SHALL show them at `/households` as a list of cards showing:
   - nickname
   - subdistrict/district
   - member summary
   - the number of upcoming events in the next 7 days
5. **Claim on sign-in.** WHEN a guest with a `guest_id` cookie signs in with Google, THE SYSTEM SHALL do all of the following:
   - move every household owned by that `guest_id` to the user (`owner_user_id = user.id`, `owner_guest_id = NULL`)
   - do it in a single transaction
   - clear the guest cookie
   - show the toast "ย้ายบ้าน N หลังเข้าบัญชีแล้ว"
6. Claiming SHALL NOT change calendar tokens. Existing calendar subscriptions keep working.
7. **Authorization.** THE backend SHALL return 404, not 403, when the caller is not the household owner. This applies to every read or write of a household, its impacts and its settings, and avoids leaking that the household exists.
8. The household page URL SHALL become `/households/{household_id}`, where `household_id` is a UUID that requires ownership.
   - The old secret-link route `/households/{token}` SHALL keep working for 30 days as read-only. It shows a prompt to sign in and claim the household.
9. The calendar feed `/cal/{calendar_token}.ics` SHALL stay public by token, with no login, because calendar apps cannot send cookies.
   - THE household settings page SHALL have "สร้างลิงก์ปฏิทินใหม่" (rotate token). Rotating invalidates the old feed.
10. Per-household settings SHALL stay per household: alert time, alert level, calendar choice and push. Account-level settings are out of scope.

### Data model changes (for design.md)

```sql
create table users (
  id uuid primary key default gen_random_uuid(),
  google_sub text unique not null,
  email text not null,
  display_name text,
  created_at timestamptz default now(),
  last_seen_at timestamptz
);

alter table households
  add column owner_user_id uuid references users(id) on delete cascade,
  add column owner_guest_id uuid,
  add column nickname text not null default 'บ้าน',
  add column last_seen_at timestamptz default now(),
  add constraint households_one_owner check (
    (owner_user_id is not null)::int + (owner_guest_id is not null)::int = 1
  );

create index on households(owner_user_id);
create index on households(owner_guest_id);
```

Existing rows: run a migration that creates a guest owner for each existing household (`owner_guest_id = gen_random_uuid()`). Those households are then reachable only through the legacy token route until claimed.

## Requirement 5: Responsive UI (mobile + desktop)

**User story:** As a resident, I want the app to look right on my phone and on my laptop, so that I can set it up on either and the judges can see it on a projector.

### Acceptance criteria

1. The layout SHALL be mobile-first and verified at widths 360, 390, 768, 1024 and 1440 px, with no horizontal scroll at any of them.
2. **Navigation.**
   - Below 768 px, THE SYSTEM SHALL use the existing bottom tab bar: วันนี้ / ประกาศ / บ้าน.
   - At 768 px and above, THE SYSTEM SHALL replace it with a top navigation bar in the red header, with the same three items plus the account menu.
3. **Content width.**
   - Forms and onboarding SHALL be capped at 640 px and centred.
   - List and calendar pages SHALL use up to 1120 px.
4. **Today page.** At 1024 px and above, the page SHALL use two columns:
   - left: the week agenda
   - right: the selected event's detail (what happens, what to do, source link)
   - On mobile, tapping an event SHALL open the detail as a bottom sheet.
5. **Announcements page.** At 1024 px and above, the page SHALL show filters as a left sidebar (category, district, date) and results on the right. On mobile, filters SHALL be a horizontal chip row plus a "ตัวกรอง" sheet.
6. **Address picker** (onboarding step 1):
   - On mobile it SHALL be full-screen: map with a fixed centre pin, search on top, bottom sheet.
   - At 1024 px and above it SHALL be split: map on the left at 60%, search and address details on the right at 40%.
7. **Onboarding steps 2–5.** Below 768 px, the Back/Next buttons SHALL be sticky at the bottom. At 768 px and above they SHALL sit inline under the form. The progress bar and step labels SHALL never wrap onto two lines; on narrow screens, show only the current step label.
8. **Households list.** One column on mobile, two columns at 768 px and above, three columns at 1280 px and above.
9. **Touch targets.** All touch targets SHALL be at least 44×44 px. Chips SHALL wrap and never overflow. Long Thai text SHALL wrap; no truncation on labels that carry meaning.
10. Use Tailwind breakpoints only (`sm` 640, `md` 768, `lg` 1024, `xl` 1280). Do not use custom media queries, except inside the map component.
11. Respect `prefers-reduced-motion`: no sheet or slide animations when it is set.
12. Visual style stays per `DESIGN.md`:
    - tear-off calendar look, paper background, calendar red
    - Anuphan font
    - no emoji in the UI; use line icons (lucide-react)
    - selected chips show only a red border and soft red fill, no check mark

## Requirement 6: Routing summary

| Route | Who | Behaviour |
|---|---|---|
| `/` | anyone | Landing page. Redirects to `/today` if the visitor has a session or a guest cookie with households |
| `/start` | after choosing guest/Google | Onboarding (address → members → routine → notes → alerts) |
| `/today` | owner | Agenda across the active household. Household switcher if there is more than one |
| `/announcements` | anyone | Public announcement list (no household needed) |
| `/households` | owner | List of my households + "เพิ่มบ้าน" |
| `/households/{id}` | owner | Household detail, calendar link, settings, delete |
| `/households/legacy/{token}` | anyone with the token | Read-only for 30 days + claim prompt |
| `/cal/{calendar_token}.ics` | calendar apps | Public feed by token |
| `/privacy` | anyone | PDPA notice |

## Out of scope (this round)

- LINE login and email/password login
- Sharing one household between several accounts (family members)
- Account-level default settings
- Admin pages

## Demo note (hackathon)

- Use guest mode during the live demo so it never depends on the Google consent screen.
- Show Google sign-in and the claim toast once, near the end, to show that data follows the user across devices.
