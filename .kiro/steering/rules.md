---
inclusion: always
---

# Hackathon Rules — AI Skill Wars: AI for Bangkok (MUST follow)

Source: official Participants Booklet (v2, 27 Nov 2026). Event: **Mon 30 Nov 2026**, Amber 1-2, BITEC Bang Na. 20 teams, 3–4 people per team, 1 team per company.

## Instant disqualification

1. **No Kiro Activity Log**, or a log showing Kiro was not used for development.
2. **Undisclosed fabricated outcome data** (AI outputs hardcoded or prepared in advance).
3. **No working core flow** connected to a real Bangkok problem.
4. **AI feature completely separated from the main flow** (e.g. a standalone "Ask AI" button).
5. **Any commit in the competition repo before 09:45** on competition day (judges check timestamps). The repo must be created on the day.

## Fabricated / mock data rules

- Do NOT hardcode AI outputs (categories, geometries, impact levels, advice, summaries) in code, seed data, or any file used at demo time.
- Do NOT pre-generate or cache AI responses to replay during the demo. Every enrichment shown must be produced live after 09:45.
- Do NOT build a "demo mode" that skips the AI.
- Fallback when the AI fails = a **second live provider**, or an honest Thai message ("ระบบอ่านประกาศนี้ไม่สำเร็จ") plus the original announcement. Nothing else.
- Fakes/stubs (fake LLM provider, fake clients) are allowed **only in tests**. Config must refuse to start if a fake is selected when `NODE_ENV=production` / `APP_ENV=production`.
- **Prepared data that is not static reference or open source must be disclosed to the judges.** In this project that means:
  - demo households (sample input),
  - raw announcements collected before the event (real data from MEA/MWA/AirBKK, collected in advance).
  Disclose in three places: `README.md` → "Data disclosure" section, a visible "ข้อมูลตัวอย่าง" label in the UI, and one sentence in the pitch.
- Penalty: undisclosed fabricated outcome data = **0 points for all of Criteria 1** and disqualification.

## Allowed

- Any pre-built code (boilerplate, scaffold, library, framework).
- Any documents / specs / steering files.
- **Static reference data**: Bangkok district and subdistrict boundaries, BTS/MRT stations, postcodes, OSM roads, PM2.5 station list. Every file in `data/` must list its source and download date in `data/README.md`.
- Deploy anywhere (not limited to AWS).

## Kiro usage

- **Kiro is mandatory for development**: writing code, generating, and assisting every step. Not required for the pitch deck.
- The Activity Log (JSON) must show Kiro was used to build the **AI logic** (pipeline, prompts, geo tools, matching), not only boilerplate or UI (Criteria 2.5).
- Credentials: $400 USD per team, handed out at 09:45. If the limit is reached, extra tokens are available on the day.
- **The Kiro sandbox credential gives access to Kiro only.** The app's own LLM calls need the team's own API keys (primary + fallback), prepared and tested before the event.
- Every team member exports their Kiro chats before 14:00. Never close or delete a chat tab before exporting.

## Competition-day schedule

| Time | What |
|---|---|
| 09:00–09:45 | Registration, equipment check, Wi-Fi test |
| 09:45–10:00 | Opening, **extended requirements announced**, Kiro credentials handed out |
| 10:00–12:00 | Hacking session 1 · **Checkpoint at 11:00** |
| 12:00–13:00 | Lunch · **judges may pre-read repos** (README, code, traces must be presentable by 12:00) |
| 13:00–14:00 | Hacking session 2 |
| **14:00** | **Submission deadline** |
| 14:45–18:00 | Live demo / pitch, order drawn by wheel, 10 min per team |
| 18:10–18:30 | Winners announced |

Effective build time is about **3 hours**. Do not build new foundation features on the day; adapt the prepared code to the extended requirements. Feature freeze at **13:40**.

## Deliverables (all mandatory, due 14:00)

1. GitHub repo, public or shared access, created on the day, no commit before 09:45.
2. Kiro Activity Log (`.json`), exported from Kiro, submitted with the repo.
3. Live demo: real end-to-end on stage, no fabricated outcome data.
4. Backup demo video ≤ 3 min. Using it costs **−5 points** (Criteria 1).
5. Pitch deck ≤ **8 content slides** (cover and thank-you not counted), covering the **6 recommended sections**. Over 8 = **−2 points** (Criteria 5.4).

## Pitch format

7 min demo + slides · 2 min Q&A · 1 min on/off stage = 10 min. Clock starts at the first spoken word. Team's own laptop via HDMI. Judges may ask technical questions to verify AI depth.

## Theme

**AI for Bangkok** — the extended requirements add to the theme, they do not change it. Three tracks:
- Smart Mobility & Traffic
- Civic & Public Service Access
- Urban Living & Environment

**A solution covering more than one track gets full Theme Alignment.** This project covers Civic & Public Service Access (agency announcements) and Urban Living & Environment (water, power, PM2.5); road closures / transit add Smart Mobility.

## Judging — 100 points, each sub-item scored independently

### Criteria 1 · Functionality & Execution (30)
| Item | Pts | What the system must do |
|---|---|---|
| 1.1 Core flow complete | 10 | End-to-end from input to AI output, no hardcoded step |
| 1.2 Stable for 10 minutes | 8 | No crash, hang, or reload. Crash during Q&A that cannot recover = max 3 |
| 1.3 Real input processing | 6 | Accepts real input; output changes with different input (paste a new announcement live) |
| 1.4 Data integrity | 4 | Real data or transparent static reference; no hidden fabricated data |
| 1.5 Error handling | 2 | Edge cases handled; never show raw errors (non-announcement text, location outside Bangkok, LLM timeout) |

### Criteria 2 · AI Integration Depth (25)
| Item | Pts | What the system must do |
|---|---|---|
| 2.1 AI is core | 8 | AI output drives the system directly (geometry → match → calendar) |
| 2.2 Multi-step orchestration | 7 | classify → extract → geocode loop with tools → guard → match → advice → calendar plan |
| 2.3 Context-aware output | 5 | Same announcement gives different results for different households |
| 2.4 Pre/post processing | 3 | Clean PDF/HTML before the LLM; validate schema and geometry after; convert to .ics |
| 2.5 Kiro usage depth | 2 | Kiro log shows AI logic built with Kiro |

### Criteria 3 · Innovation & Problem Fit (20)
| Item | Pts | What to show |
|---|---|---|
| 3.1 Problem-reality fit | 5 | Real Bangkok problem with credible insight, not generic |
| 3.2 AI necessity | 5 | Free-text Thai areas ("ฝั่งเลขคี่ตั้งแต่ซอย7ถึงซอย15", "จากแยกถึงคลอง") cannot be solved by regex |
| 3.3 Solution originality | 4 | Clear differentiation from MWA onMobile, MEA Smart Life, Antenno |
| 3.4 Scope clarity | 3 | Scope fits one day |
| 3.5 Theme alignment | 3 | More than one track = full points |

### Criteria 4 · UX / Design (10)
| Item | Pts | What to show |
|---|---|---|
| 4.1 Flow clarity | 3 | Audience understands what, who, and result within the first 2 minutes of demo |
| 4.2 Usability | 3 | Usable without a manual; clear labels and feedback |
| 4.3 Design consideration | 2 | Diverse users considered and justified in the pitch (infants, elderly, medical-device users, renters, commuters) |
| 4.4 Implementation quality | 1 | Design is actually implemented, visible in the demo |
| 4.5 Demo communicability | 1 | Form factor (calendar) communicates value within 7 minutes |

### Criteria 5 · Pitch & Business Viability (15)
| Item | Pts | What to show |
|---|---|---|
| 5.1 Problem articulation | 3 | Sharp problem in the first 2 minutes: who is affected and how much |
| 5.2 Solution communication | 4 | Solution and the role of AI, linked directly to the problem |
| 5.3 User & use case clarity | 3 | Clear personas, never "everyone in Bangkok" |
| 5.4 Pitch deck quality | 3 | ≤ 8 content slides, 6 recommended sections |
| 5.5 Viability & next steps | 2 | Adoption path, partnership (e.g. BMA district offices, MWA/MEA data feeds), scale plan |

## Automatic deductions

| Situation | Penalty |
|---|---|
| Backup video used | −5 (Criteria 1) |
| Crash during Q&A, not recovered | Item 1.2 capped at 3 |
| Pitch deck over 8 content slides | −2 (Item 5.4) |
| Undisclosed fabricated outcome data | 0 for all of Criteria 1 |

## Judges

- Amazon Web Services (Thailand) — Sr. Solution Architect
- COM7 — Cloud Engineer
- **BMA Digital Office (สำนักดิจิทัล กรุงเทพมหานคร)** — Director, Digital Strategy Division → include at least one BMA data source (AirBKK PM2.5) and a BMA adoption path
- Thai Programmers Association — former President

## Logistics

BYOD laptops. Event Wi-Fi, power strips, and stage HDMI provided. No food or water provided. Bring a mobile hotspot, HDMI/USB-C adapters, and test phones.
