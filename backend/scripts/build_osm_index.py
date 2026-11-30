"""Build data/bkk_roads.json.gz: every named highway way in Bangkok from OpenStreetMap (ODbL).

Static reference data, built once before the event (see data/README.md).

Preferred (fast, reliable): from a Geofabrik extract
    curl -L -o /tmp/thailand.osm.pbf https://download.geofabrik.de/asia/thailand/thailand-latest.osm.pbf
    .venv/bin/python -m scripts.build_osm_index --pbf /tmp/thailand.osm.pbf

Fallback: from Overpass in tiles (slow; rerun to fill tiles that failed)
    .venv/bin/python -m scripts.build_osm_index
"""

import asyncio
import gzip
import json
import sys
import time

import httpx

from app.config import ROOT, get_settings
from app.pipeline.geometry import BKK_BBOX

NAME_KEYS = ("name", "name:th", "alt_name", "old_name", "official_name", "short_name")
OUT = ROOT / "data" / "bkk_roads.json.gz"
TILES_DIR = ROOT / "data" / "osm_tiles"
NX, NY = 6, 5


async def fetch_tile(client: httpx.AsyncClient, urls: list[str], bbox: tuple[float, float, float, float]) -> list[dict] | None:
    s, w, n, e = bbox[1], bbox[0], bbox[3], bbox[2]
    ql = f'[out:json][timeout:120];way["highway"]["name"]({s},{w},{n},{e});out tags geom;'
    for url in urls:
        try:
            r = await client.post(url, data={"data": ql})
            if r.status_code == 200:
                return r.json().get("elements", [])
            print(f"   {url} HTTP {r.status_code}", file=sys.stderr)
        except httpx.HTTPError as ex:
            print(f"   {url} {type(ex).__name__}", file=sys.stderr)
    return None


def from_pbf(path: str) -> None:
    import osmium  # optional dependency: pip install osmium

    x0, y0, x1, y1 = BKK_BBOX
    ways = []
    fp = (osmium.FileProcessor(path, osmium.osm.NODE | osmium.osm.WAY).with_locations()
          .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter("highway")))
    for w in fp:
        tags = dict(w.tags)
        names = sorted({tags[k] for k in NAME_KEYS if tags.get(k)})
        if not names:
            continue
        try:
            coords = [[round(n.lon, 6), round(n.lat, 6)] for n in w.nodes]
        except osmium.InvalidLocationError:
            continue
        if len(coords) < 2 or not any(x0 <= c[0] <= x1 and y0 <= c[1] <= y1 for c in coords):
            continue
        ways.append({"n": names, "h": tags.get("highway"), "c": coords})
    payload = {"source": f"OpenStreetMap contributors (ODbL), Geofabrik extract {path.rsplit('/', 1)[-1]}",
               "built": time.strftime("%Y-%m-%d"), "bbox": BKK_BBOX, "tiles_missing": 0, "ways": ways}
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT} ({len(ways)} ways, {OUT.stat().st_size / 1e6:.1f} MB)")


async def main() -> None:
    s = get_settings()
    urls = [u.strip() for u in s.overpass_url.split(",") if u.strip()]
    TILES_DIR.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = BKK_BBOX
    dx, dy = (x1 - x0) / NX, (y1 - y0) / NY
    async with httpx.AsyncClient(timeout=180, headers={"user-agent": s.osm_user_agent}) as client:
        for i in range(NX):
            for j in range(NY):
                path = TILES_DIR / f"{i}_{j}.json"
                if path.exists():
                    continue
                bbox = (x0 + i * dx, y0 + j * dy, x0 + (i + 1) * dx, y0 + (j + 1) * dy)
                t = time.time()
                elements = await fetch_tile(client, urls, bbox)
                if elements is None:
                    print(f"tile {i},{j} FAILED (rerun later)")
                    continue
                path.write_text(json.dumps(elements, ensure_ascii=False))
                print(f"tile {i},{j}: {len(elements)} ways in {time.time() - t:.0f}s")

    ways: dict[int, dict] = {}
    missing = 0
    for i in range(NX):
        for j in range(NY):
            path = TILES_DIR / f"{i}_{j}.json"
            if not path.exists():
                missing += 1
                continue
            for el in json.loads(path.read_text()):
                if el.get("type") != "way" or not el.get("geometry"):
                    continue
                tags = el.get("tags", {})
                names = sorted({tags[k] for k in NAME_KEYS if tags.get(k)})
                ways[el["id"]] = {"n": names, "h": tags.get("highway"),
                                  "c": [[round(p["lon"], 6), round(p["lat"], 6)] for p in el["geometry"]]}
    payload = {"source": "OpenStreetMap contributors (ODbL) via Overpass API", "built": time.strftime("%Y-%m-%d"),
               "bbox": BKK_BBOX, "tiles_missing": missing, "ways": list(ways.values())}
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT} ({len(ways)} ways, {missing} tiles missing, {OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--pbf":
        from_pbf(sys.argv[2])
    else:
        asyncio.run(main())
