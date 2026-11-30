# Design system — ปฏิทินฉีก (Thai tear-off day calendar)

The interface borrows four things from the tear-off calendar hanging in every Thai shophouse and kitchen: newsprint sheets, calendar red, a colour for every weekday, and the act of tearing off a day. Layout, navigation and controls stay ordinary mobile-app conventions.

Tokens live in `frontend/app/globals.css` (`:root` + `@theme inline`, Tailwind v4). Mobile-first, single column, max width 640px. Light only: the scene is a phone in a lit living room at 20:00 and a bright stage screen.

## Colour

| Role | Token | Value | Use |
|---|---|---|---|
| Paper ground | `--paper` | `#fcfcfa` | page background |
| Sheet | `--sheet` | `#ffffff` | cards, day sheets |
| Ink | `--ink` / `--ink-2` / `--ink-3` | `#17140f` / `#48423b` / `#6f675f` | text, secondary, muted (all ≥ 4.5:1 on paper) |
| Rule | `--rule` / `--rule-strong` | `#e6e1d9` / `#cfc8bd` | dividers, control borders |
| Calendar red | `--red` / `--red-deep` / `--red-wash` | `#d21f26` / `#a8141b` / `#fdecec` | header band, primary action, Sunday numerals, map geometry, focus ring, selection |
| Weekday strip | `--day-sun` … `--day-sat` | red, yellow, pink, green, orange, blue, purple | 18px strip on top of each day sheet (Thai day colours) |
| Category | `--cat-water/power/road/pm25` (+ `-wash`) | blue / amber / burnt orange / slate | category badge with icon + label |
| Actor | `--ai` / `--tool` (+ `-wash`) | deep green / ochre | AI and tool steps in the pipeline trace |
| Impact | `--lvl-high/medium/low` | red / amber / slate | level dot + label (never colour alone) |

## Type

- **Anuphan** (`--font-sans`): all UI text, 400–700.
- **Sarabun** (`--font-doc`): original notice text only — the face of Thai government documents.
- **Barlow Condensed** (`--font-num`, `.num` class): date numerals (7.5rem on the hero sheet, 3.4rem on list sheets), times, counts. Tabular lining figures.
- Headings 1.6rem/700 with `text-balance`; body 16px/1.55; labels 0.92rem/600.

## Components

- **DaySheet** (`components/DaySheet.tsx`): perforated top edge (CSS mask), weekday strip, giant numeral, dashed rule before content. `size="lg"` hero, `size="md"` list row with numeral column. `stacked` adds two sheets peeking underneath.
- **TearCalendar**: today's sheet on top; “ฉีกไปวันที่มีเรื่องถัดไป” tears it away (`animate-tear`) and the next day drops in (`animate-drop`). Empty day = “วันนี้ไม่มีเรื่องกระทบบ้านคุณ”.
- **PlanSheet**: a household's plan as a day sheet — headline, summary, timed actions (Barlow time + priority tag + need chips), “ทำไมเป็นบ้านนี้”, .ics action.
- **PipelineTrace**: vertical station line; ink dot = done, gold = warning, red = failed, pulsing red ring = running; actor chip AI/โค้ด/เครื่องมือ; “ดูเบื้องหลัง” reveals tool calls (rejected calls in red wash) or JSON.
- **Chip**: 44px pill toggle, ink when selected (AI-suggested chips use `--ai`).
- **Button**: 48px, radius 10px; primary red, secondary bordered, danger outlined.
- **Callout**: info (paper-2), error (red wash), ok (AI wash).
- App shell: red header band with Thai date, bottom tab bar (วันนี้ / วางประกาศ / บ้าน), 60px targets, safe-area insets.

## Motion

One authored moment: the sheet. `sheet-drop` 520ms expo-out when plans arrive (staggered 120ms), `sheet-tear` 420ms when tearing a day, `station-pulse` on the running pipeline step. All disabled under `prefers-reduced-motion`.

## Map

Leaflet with OpenStreetMap tiles desaturated (`filter: grayscale(.9)`) so calendar red owns the geometry. Households are white-ringed dots coloured by impact level; affected homes get a permanent label.
