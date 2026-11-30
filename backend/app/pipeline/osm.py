"""OpenStreetMap lookups (Overpass + Nominatim) with an on-disk cache.

The cache only stores OSM reference data (road/soi geometry, place points, district polygons) —
never AI output — so it is static reference data under ODbL. See data/README.md.
"""

import asyncio
import gzip
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from shapely.geometry import LineString, Point, shape

from ..config import Settings
from . import geometry as geo


class OSMError(Exception):
    pass


def _re_escape(s: str) -> str:
    return re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\\\1", s.strip())


def _loose(name: str) -> str:
    """Regex for a road name that tolerates OSM spacing variants: 'บางนา - ตราด', 'ลาดพร้าว101'."""
    return re.escape(name).replace("\\-", " ?- ?").replace(" ", " ?").replace("\\ ", " ?")


def split_soi(name: str) -> tuple[str, int | None]:
    """'ซอยลาดพร้าว 112' -> ('ลาดพร้าว', 112); 'ถนนสุขุมวิท' -> ('สุขุมวิท', None)."""
    m = re.match(r"^(?:ซอย|ซ\.)\s*(.+?)\s*(\d+)(?:\s*[(/].*)?$", name.strip())
    if m:
        return re.sub(r"\s*-\s*", "-", m.group(1).strip()), int(m.group(2))
    return re.sub(r"\s*-\s*", "-", normalize_road(re.sub(r"^ซอย\s*", "", name))), None


def normalize_road(name: str) -> str:
    n = name.strip()
    n = re.sub(r"^(ถนน|ถ\.)\s*", "", n)
    return re.sub(r"\s+", " ", n)


class OSMClient:
    def __init__(self, settings: Settings):
        self.s = settings
        self.cache_dir: Path = settings.osm_cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._nominatim_lock = asyncio.Lock()
        self._last_nominatim = 0.0
        self._headers = {"user-agent": settings.osm_user_agent, "accept-language": "th,en"}
        self._index: list[dict] | None = None
        self._bboxes: list[tuple[float, float, float, float]] | None = None

    def _cache_get(self, key: str) -> Any | None:
        p = self.cache_dir / f"{hashlib.sha1(key.encode()).hexdigest()}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def _cache_put(self, key: str, value: Any) -> None:
        p = self.cache_dir / f"{hashlib.sha1(key.encode()).hexdigest()}.json"
        p.write_text(json.dumps({"query": key, "fetched_at": time.strftime("%Y-%m-%d"), "data": value}, ensure_ascii=False))

    async def _overpass(self, ql: str) -> list[dict]:
        cached = self._cache_get(ql)
        if cached is not None:
            return cached["data"]
        errors = []
        for url in [u.strip() for u in self.s.overpass_url.split(",") if u.strip()]:
            try:
                async with httpx.AsyncClient(timeout=25, headers=self._headers) as c:
                    r = await c.post(url, data={"data": ql})
                if r.status_code == 200:
                    elements = r.json().get("elements", [])
                    self._cache_put(ql, elements)
                    return elements
                errors.append(f"{url} HTTP {r.status_code}")
            except httpx.HTTPError as e:
                errors.append(f"{url} {type(e).__name__}")
        raise OSMError("Overpass failed: " + "; ".join(errors))

    async def _nominatim(self, params: dict[str, Any]) -> list[dict]:
        key = "nominatim:" + json.dumps(params, sort_keys=True, ensure_ascii=False)
        cached = self._cache_get(key)
        if cached is not None:
            return cached["data"]
        async with self._nominatim_lock:  # Nominatim policy: max 1 request/second
            wait = 1.1 - (time.monotonic() - self._last_nominatim)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                async with httpx.AsyncClient(timeout=20, headers=self._headers) as c:
                    r = await c.get(f"{self.s.nominatim_url}/search", params={"format": "jsonv2", **params})
            except httpx.HTTPError as e:
                raise OSMError(f"Nominatim failed: {type(e).__name__}") from e
            finally:
                self._last_nominatim = time.monotonic()
        if r.status_code != 200:
            raise OSMError(f"Nominatim HTTP {r.status_code}")
        data = r.json()
        self._cache_put(key, data)
        return data

    @staticmethod
    def _ways(elements: list[dict]) -> list[dict]:
        return [e for e in elements if e.get("type") == "way" and e.get("geometry")]

    def _local(self) -> list[dict] | None:
        """Bangkok road index built by scripts/build_osm_index.py (static OSM reference data)."""
        if self._index is None:
            path = self.s.osm_cache_dir.parent / "bkk_roads.json.gz"
            if path.exists():
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    self._index = json.load(f)["ways"]
            else:
                self._index = []
        return self._index or None

    def _local_search(self, pattern: str) -> tuple[list[LineString], list[str]] | None:
        index = self._local()
        if index is None:
            return None
        rx = re.compile(pattern)
        hits = [w for w in index if any(rx.search(n) for n in w["n"])]
        if not hits:
            return [], []
        names = sorted({n for w in hits for n in w["n"] if rx.search(n)})
        return geo.lines_from_ways([[tuple(c) for c in w["c"]] for w in hits]), names

    async def road_lines(self, road: str) -> tuple[list[LineString], list[str]]:
        base = normalize_road(road)
        local = self._local_search(f"^(ถนน ?)?{_loose(base)}$")
        if local is not None:  # the local index covers all of Bangkok; a miss there is a real miss
            return local
        name = _re_escape(base)
        ql = (
            '[out:json][timeout:30];area["ISO3166-2"="TH-10"]->.bkk;'
            f'way["highway"]["name"~"^(ถนน ?)?{name}$"](area.bkk);out geom;'
        )
        ways = self._ways(await self._overpass(ql))
        coords = [[(p["lon"], p["lat"]) for p in w["geometry"]] for w in ways]
        names = sorted({w.get("tags", {}).get("name", "") for w in ways})
        return (geo.lines_from_ways(coords) if coords else []), names

    async def soi_lines(self, road: str, soi: int) -> tuple[list[LineString], list[str]]:
        base = normalize_road(road)
        local = self._local_search(f"^(ซอย ?|ซ\\. ?)?{_loose(base)} ?{soi}( ?[(].*[)])?$")
        if local is not None:
            return local
        name = _re_escape(base)
        ql = (
            '[out:json][timeout:30];area["ISO3166-2"="TH-10"]->.bkk;'
            f'way["highway"]["name"~"^(ซอย ?|ซ\\\\. ?)?{name} ?{soi}( ?[(].*[)])?$"](area.bkk);out geom;'
        )
        ways = self._ways(await self._overpass(ql))
        coords = [[(p["lon"], p["lat"]) for p in w["geometry"]] for w in ways]
        names = sorted({w.get("tags", {}).get("name", "") for w in ways})
        return (geo.lines_from_ways(coords) if coords else []), names

    async def search_place(self, query: str, limit: int = 5) -> list[dict]:
        b = geo.BKK_BBOX
        data = await self._nominatim({
            "q": query, "countrycodes": "th", "limit": limit, "bounded": 1,
            "viewbox": f"{b[0]},{b[3]},{b[2]},{b[1]}",
        })
        return [
            {"name": d.get("display_name", "")[:120], "lat": float(d["lat"]), "lng": float(d["lon"]),
             "type": f"{d.get('category', '')}/{d.get('type', '')}"}
            for d in data
        ]

    def suggest_roads(self, query: str, limit: int = 4) -> list[dict]:
        """Road/soi names from the local Bangkok index that contain the query (spaces ignored). Instant and offline."""
        index = self._local()
        q = re.sub(r"\s+", "", query)
        if index is None or len(q) < 2:
            return []
        best: dict[str, list] = {}
        for w in index:
            for n in w["n"]:
                if q in re.sub(r"\s+", "", n) and (n not in best or len(w["c"]) > len(best[n])):
                    best[n] = w["c"]
        names = sorted(best, key=lambda n: (not re.sub(r"\s+", "", n).startswith(q), len(n)))[:limit]
        out = []
        for n in names:
            lng, lat = best[n][len(best[n]) // 2]
            out.append({"name": f"{n}, กรุงเทพมหานคร", "lat": lat, "lng": lng, "type": "highway/road", "source": "osm_roads"})
        return out

    async def photon_search(self, query: str, limit: int = 5) -> list[dict]:
        b = geo.BKK_BBOX
        params = {"q": query, "limit": limit, "lang": "default", "lat": 13.75, "lon": 100.5,
                  "bbox": f"{b[0]},{b[1]},{b[2]},{b[3]}"}
        key = "photon:" + json.dumps(params, sort_keys=True, ensure_ascii=False)
        cached = self._cache_get(key)
        if cached is not None:
            data = cached["data"]
        else:
            try:
                async with httpx.AsyncClient(timeout=8, headers=self._headers) as c:
                    r = await c.get(self.s.photon_url, params=params)
            except httpx.HTTPError as e:
                raise OSMError(f"Photon failed: {type(e).__name__}") from e
            if r.status_code != 200:
                raise OSMError(f"Photon HTTP {r.status_code}")
            data = r.json().get("features", [])
            self._cache_put(key, data)
        out = []
        for f in data:
            p, (lng, lat) = f.get("properties", {}), f["geometry"]["coordinates"]
            if not geo.in_bangkok(lng, lat):
                continue
            parts = [p.get("name"), p.get("street"), p.get("district"), p.get("city")]
            out.append({"name": ", ".join(x for x in parts if x)[:120], "lat": lat, "lng": lng,
                        "type": f"{p.get('osm_key', '')}/{p.get('osm_value', '')}", "source": "photon"})
        return out

    def nearest_named_way(self, lat: float, lng: float, max_m: float = 120) -> tuple[str, float] | None:
        """Closest named road/soi to a point, from the local index. Sois win over main roads when both are close."""
        index = self._local()
        if index is None:
            return None
        if self._bboxes is None:
            self._bboxes = [(min(c[0] for c in w["c"]), min(c[1] for c in w["c"]), max(c[0] for c in w["c"]), max(c[1] for c in w["c"])) for w in index]
        pad = max_m / 100_000
        pt = Point(lng, lat)
        best: tuple[str, float] | None = None
        for w, (x0, y0, x1, y1) in zip(index, self._bboxes):
            if not (x0 - pad <= lng <= x1 + pad and y0 - pad <= lat <= y1 + pad):
                continue
            d = geo.distance_m(LineString(w["c"]), pt)
            name = next((n for n in w["n"] if n.startswith(("ซอย", "ซ."))), w["n"][0])
            score = d - (25 if name.startswith(("ซอย", "ซ.")) else 0)
            if d <= max_m and (best is None or score < best[1]):
                best = (name, score)
        return best

    async def reverse(self, lat: float, lng: float) -> dict:
        data = await self._nominatim_reverse({"lat": round(lat, 5), "lon": round(lng, 5), "zoom": 16})
        return data.get("address", {}) if isinstance(data, dict) else {}

    async def _nominatim_reverse(self, params: dict[str, Any]) -> dict:
        key = "nominatim-reverse:" + json.dumps(params, sort_keys=True)
        cached = self._cache_get(key)
        if cached is not None:
            return cached["data"]
        async with self._nominatim_lock:
            wait = 1.1 - (time.monotonic() - self._last_nominatim)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                async with httpx.AsyncClient(timeout=15, headers=self._headers) as c:
                    r = await c.get(f"{self.s.nominatim_url}/reverse", params={"format": "jsonv2", **params})
            except httpx.HTTPError as e:
                raise OSMError(f"Nominatim reverse failed: {type(e).__name__}") from e
            finally:
                self._last_nominatim = time.monotonic()
        if r.status_code != 200:
            raise OSMError(f"Nominatim reverse HTTP {r.status_code}")
        data = r.json()
        self._cache_put(key, data)
        return data

    async def district_polygon(self, district: str):
        name = re.sub(r"^(เขต|อำเภอ)\s*", "", district.strip())
        data = await self._nominatim({
            "q": f"เขต{name} กรุงเทพมหานคร", "countrycodes": "th", "limit": 3, "polygon_geojson": 1,
            "polygon_threshold": 0.0005,
        })
        for d in data:
            gj = d.get("geojson") or {}
            if gj.get("type") in ("Polygon", "MultiPolygon"):
                return shape(gj)
        return None
