---
inclusion: always
---
# Tech

- Backend: Python 3.14 venv at backend/.venv, FastAPI, uvicorn, httpx (async), pydantic v2, pydantic-settings,
  shapely 2, pypdf, python-multipart, cryptography. Tests: pytest + pytest-asyncio (asyncio_mode=auto) + respx,
  offline with the fake LLM provider and stub OSM. Run: `cd backend && .venv/bin/python -m pytest -q`.
- Storage: SQLite via sqlite3 in app/db.py only; rows store pydantic JSON.
- LLM: Gemini REST v1beta `models/{model}:generateContent` via httpx (no SDK). JSON output with responseSchema;
  tool use with a manual function-calling loop that echoes the model content verbatim. No temperature for
  gemini-3+. Primary GEMINI_MODEL=gemini-3.8-flash, live fallback FALLBACK_MODEL=gemini-3.5-flash-lite.
  When both fail: "ระบบอ่านประกาศนี้ไม่สำเร็จ" + the original notice. Never canned output.
- Maps: OpenStreetMap only. Local index data/bkk_roads.json.gz first; Overpass only without the index;
  Nominatim (1 req/s, cached in data/osm_cache) for places/districts/reverse; Photon for search-as-you-type.
- Live feeds (app/sync.py + pipeline/sources.py): Air4Thai hourly, MWA GIS 1125 every 15 min, MEA planned outages
  hourly (HTML table), Longdo Traffic every 5 min. Code filters (Bangkok, not ended, not seen, max 5 new per feed
  per run) before anything reaches the AI; feed notices run through the same pipeline, two at a time.
  SYNC_ENABLED=false turns the schedule off (tests always do).
- Auth: admin = `Authorization: Bearer <ADMIN_TOKEN>` (empty = closed); household = `X-Household-Token`
  (its ics_token); anything else on a household route = 404. Tokens never appear in logs.
- Frontend: Next.js 16 App Router + TypeScript + Tailwind v4, client components calling `/api/*`
  (rewritten to the backend on :8000). Leaflet with OSM tiles, lucide-react, fonts Anuphan / Sarabun / Barlow Condensed.
  Check: `cd frontend && npx tsc --noEmit && npx eslint .`. Never run `npm run build` while `npm run dev` is running.
- All user-facing text is Thai. Never show raw errors or stack traces to users.
