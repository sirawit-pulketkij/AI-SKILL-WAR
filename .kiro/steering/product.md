---
inclusion: always
---
# Product: ปฏิทินเมือง กรุงเทพ (Bangkok City Calendar)

AI reads raw Thai agency notices (MWA water outage, MEA power cut, road closures, AirBKK/Air4Thai PM2.5),
works out which households are actually affected, and writes a personal action plan into that household's
calendar. Households that are not affected receive nothing ("silence is the default").

Two audiences:
- Admin (`/admin`, ADMIN_TOKEN): pastes/uploads notices, watches the live feed sync, reads the full AI trace.
- Household (token saved on the phone): sees only its own feed, tear-off calendar and per-notice plan.

Design personas (households are always created live through the form; the product holds no demo or sample data):
- Lat Phrao soi 112 townhouse, 1-year-old baby on formula.
- Bang Na-Trat soi 14 house, mother 78 on an oxygen concentrator 24h.
- Sukhumvit soi 11 condo floor 24, asthma, commutes boat + BTS + bus via Rama 9 / Phetchaburi.
- Lat Phrao soi 71 house, bedridden father on an air mattress (same road as #1 but outside the range).

Principles:
1. Code decides who is affected and computes every number and time; the model reads language and writes plans.
2. Every extracted field carries an evidence quote that must exist verbatim in the original notice.
3. Every AI step is visible as a trace step in the admin UI.
4. Lead with the action, then the reason, then the source. Plain Thai, no bureaucratic tone.
5. Design for the most vulnerable member of the household first.

Design system: #[[file:DESIGN.md]] · Product context: #[[file:PRODUCT.md]]
