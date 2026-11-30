# HTML snapshots of the real frontend

Static, editable copies of the app's screens, rendered from the running code by `frontend/scripts/snapshot/`.
Use them to restyle by hand; the edits are ported back into `frontend/` later, by hand. The app never loads these files.

## Before you run

1. Backend on :8000 and `cd frontend && npm run dev` on :3000.
2. `ADMIN_TOKEN` set in the repo-root `.env`.
3. At least one household created through `/households/new`.
4. At least one notice run through the pipeline (`/admin/notices/new`), ideally one that affects that household.

## Run

```sh
cd frontend
npx playwright install chromium   # once
npm run snapshot
```

Open `design/snapshots/index.html`. Screens whose data is missing are listed as skipped, with what to create first.

| File | Route |
|---|---|
| `home.html` | `/` |
| `household.html` | `/households/[id]` |
| `household-notice.html` | `/households/[id]/notices/[nid]` |
| `household-new.html` | `/households/new` |
| `admin.html` | `/admin` |
| `admin-notice-new.html` | `/admin/notices/new` |
| `admin-notice.html` | `/admin/notices/[id]` |
| `admin-sources.html` | `/admin/sources` |

Options (environment variables): `SNAPSHOT_HOUSEHOLD_ID`, `SNAPSHOT_NOTICE_ID` (default: newest),
`SNAPSHOT_ONLY=home,admin`, `SNAPSHOT_BASE_URL`, `SNAPSHOT_DB_PATH`.

## Editing

- Each file is standalone: the app's compiled CSS is inlined and JavaScript is removed (buttons and tabs do not work).
- The Tailwind v4 browser CDN and the app's tokens are included, so you can add any utility class,
  for example `bg-red`, `text-ink-3`, `bg-ai-wash`, `font-num` and it works on refresh (needs internet).
- Fonts (Anuphan, Sarabun, Barlow Condensed) load from Google Fonts. Map tiles load from OpenStreetMap; maps are not interactive.
- Re-running `npm run snapshot` overwrites the files. Copy a file before editing if you want to keep both.

## Privacy

Admin and household tokens are replaced with `•••` in every file. The `.html` files still contain your local
household and notice content, so they are git-ignored and stay out of the competition repo.
