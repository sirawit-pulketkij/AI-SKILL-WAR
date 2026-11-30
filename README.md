# ปฏิทินเมือง กรุงเทพ

ปฏิทินเมือง (Bangkok City Calendar) reads raw Thai agency notices (MWA water, MEA power, road closures, AirBKK PM2.5), works out which households they actually affect, and writes a personal action plan into that person's calendar. Success means a household learns about an outage the evening before, with the one or two things it specifically has to do, and hears nothing on days that do not concern it.

## Data disclosure

- **No sample or prepared data.** Notices come from live agency feeds (Air4Thai, MWA GIS 1125, MEA planned outages, Longdo Traffic) or are pasted by the admin.
- **Households sign up live** through the form. The product holds no demo households.
- **`data/` holds static OpenStreetMap reference data** (roads, soi and district boundaries, ODbL). The source and download date of each file are listed in `data/README.md`.
