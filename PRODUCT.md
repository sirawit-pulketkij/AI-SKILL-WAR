# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

FastAPI (Python) backend + Next.js (App Router, TypeScript) frontend. SQLite for storage. Gemini as the LLM. Google Calendar API (OAuth, `calendar.app.created`) plus an `.ics` feed/download as the no-setup path. Confirmed by the user on 2026-11-29.

## Users

Bangkok residents who never read utility and agency notices until the water or power has already stopped. Personas used throughout the demo and pitch (design personas; the demo creates households live):

- A developer in Lat Phrao with a one-year-old, who has to store water and boiled water for formula.
- A carer in Bang Na whose 78-year-old mother uses an oxygen concentrator; a power cut is a medical event.
- An office worker who commutes boat + BTS + bus and needs road-closure notices on the route, not near home.

Judges (AWS, COM7, BMA Digital Office, Thai Programmers Association) are a secondary audience: they watch a 7-minute live demo on a phone mirrored to the stage screen and may ask how the AI works.

## Product Purpose

ปฏิทินเมือง (Bangkok City Calendar) reads raw Thai agency notices (MWA water, MEA power, road closures, AirBKK PM2.5), works out which households they actually affect, and writes a personal action plan into that person's calendar. Success means a household learns about an outage the evening before, with the one or two things it specifically has to do, and hears nothing on days that do not concern it.

## Positioning

Per-household, not per-district: the same notice produces a different plan (or silence) for each household, because the AI turns free-text Thai areas ("ฝั่งเลขคี่ตั้งแต่ซอย 7 ถึงซอย 15", "จากแยกถึงคลอง") into geometry and the household profile into concrete needs. MWA onMobile, MEA Smart Life and Antenno each cover one agency and stop at "there is a notice in your district". The calendar is the delivery channel people already open daily; no new app to check.

## Operating Context

- Setup once on a phone: pin home, road and soi, who lives there (many structured options plus free text), commute.
- Notices arrive by paste (demo) or scheduled fetch; every AI step runs live and leaves a trace.
- Output lands in a separate "ปฏิทินเมือง" Google calendar: events are free/transparent, reminders at 20:00 the night before, urgent items get a short popup.
- Competition rules: no hardcoded or pre-generated AI output, honest Thai failure message ("ระบบอ่านประกาศนี้ไม่สำเร็จ") plus original text when the AI fails, no demo or sample data in the product.

## Capabilities and Constraints

- Multi-step pipeline: clean, classify, extract with evidence quotes, geocode with tools and self-correction, guard, match in code, personalised advice with coverage check, calendar plan.
- Code (not the model) decides who is affected and computes all times and distances.
- Primary LLM Gemini; fallback is a second live model, never canned text.
- Google OAuth app in Testing mode: personal Gmail test users only; refresh tokens expire in 7 days.

## Evidence on Hand

- Concept page, demo-flow mockup and architecture page (claude.ai artifacts, 29 Nov 2026).
- No real usage numbers, call-centre statistics, or partner agreements exist; none may be invented.

## Product Principles

1. Silence is the default; only what affects this household appears.
2. Lead with the action, then the reason, then the source.
3. Every claim traces back to the original notice text.
4. Show the AI's work: each step is visible and inspectable, never a black box.
5. Design for the most vulnerable member of the household first.

## Accessibility & Inclusion

Thai-first copy in plain language, readable by elderly users and carers: large tap targets, high contrast, no information carried by colour alone, works at 360px width.
