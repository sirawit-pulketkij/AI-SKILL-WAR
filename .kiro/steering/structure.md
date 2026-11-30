---
inclusion: always
---
# Structure

backend/app/
  config.py models.py db.py state.py auth.py logredact.py main.py
  llm/        base.py gemini.py openai_compat.py router.py fake.py (fake = tests only)
  pipeline/   preprocess → understand (classify, extract, guard) → geocode (+osm, geometry) → match (+schedule)
              → advise → orchestrator (8 traced steps, retention, backfill) · airquality (Air4Thai)
  calendar/   plan.py (one all-day banner per day, actions in description) · ics.py · google.py
  reference/  districts.py (50 Bangkok districts)
backend/tests/   pytest, no network
backend/scripts/ build_osm_index.py, prefetch_osm.py
frontend/app/    / · /notices · /households · /households/new · /households/open · /households/[id]
                 · /households/[id]/edit · /households/[id]/notices/[nid] · /admin · /admin/notices/new · /admin/notices/[id]
frontend/components/ AppShell DaySheet HouseholdForm LocationPicker MapView PipelineTrace PlanSheet TearCalendar ui
frontend/lib/    api.ts auth.ts geo.ts thai.ts useMyHouseholds.ts
data/            bkk_roads.json.gz, osm_cache/, certs/, README.md (source + date of every file)
