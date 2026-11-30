"""Warm the OSM reference cache (roads, soi junctions, district polygons) for the roads used in tests and demos.

Run once before a demo:  .venv/bin/python -m scripts.prefetch_osm
Only OpenStreetMap reference data is cached (data/osm_cache). No AI output is stored.
"""

import asyncio

from app.config import get_settings
from app.pipeline.geocode import Grounder
from app.pipeline.osm import OSMClient, OSMError

ROADS = ["ลาดพร้าว", "โชคชัย 4", "บางนา-ตราด", "สุขุมวิท", "พระราม 9", "เพชรบุรีตัดใหม่"]
SOIS = [("ลาดพร้าว", n) for n in (71, 101, 112, 130)] + [("บางนา-ตราด", n) for n in (10, 14, 18)] + [("สุขุมวิท", n) for n in (7, 11, 15)]
DISTRICTS = ["วังทองหลาง", "ลาดพร้าว", "บางนา", "วัฒนา", "ห้วยขวาง", "บางกะปิ"]
PLACES = ["แยกพระราม 9", "แยกอโศก-เพชรบุรี"]


async def main() -> None:
    osm = OSMClient(get_settings())
    grounder = Grounder(None, osm, 1)
    for road in ROADS:
        try:
            lines, names = await osm.road_lines(road)
            print(f"road  {road:<16} parts={len(lines)} {names[:2]}")
        except OSMError as e:
            print(f"road  {road:<16} FAILED {e}")
    for road, soi in SOIS:
        try:
            r = await grounder._soi_junction(road, soi)
            print(f"soi   {road} {soi:<4} {r.get('source', '-')} {r.get('lat')},{r.get('lng')}")
        except OSMError as e:
            print(f"soi   {road} {soi} FAILED {e}")
    for d in DISTRICTS:
        try:
            print(f"เขต   {d:<12} {'ok' if await osm.district_polygon(d) is not None else 'not found'}")
        except OSMError as e:
            print(f"เขต   {d} FAILED {e}")
    for q in PLACES:
        try:
            print(f"place {q:<18} {len(await osm.search_place(q))} candidates")
        except OSMError as e:
            print(f"place {q} FAILED {e}")


if __name__ == "__main__":
    asyncio.run(main())
