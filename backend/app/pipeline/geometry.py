"""Metric geometry on lon/lat using a local equirectangular projection (accurate to <1% inside Bangkok)."""

import math

import shapely
from shapely.geometry import LineString, MultiLineString, Point, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge, nearest_points, substring

LAT0 = 13.75
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LNG = 111_320.0 * math.cos(math.radians(LAT0))

# Bangkok Metropolis bounding box (generous)
BKK_BBOX = (100.32, 13.49, 100.95, 13.96)  # min lng, min lat, max lng, max lat


def to_m(g: BaseGeometry) -> BaseGeometry:
    return shapely.transform(g, lambda c: c * [M_PER_DEG_LNG, M_PER_DEG_LAT])


def to_deg(g: BaseGeometry) -> BaseGeometry:
    return shapely.transform(g, lambda c: c / [M_PER_DEG_LNG, M_PER_DEG_LAT])


def in_bangkok(lng: float, lat: float) -> bool:
    return BKK_BBOX[0] <= lng <= BKK_BBOX[2] and BKK_BBOX[1] <= lat <= BKK_BBOX[3]


def length_m(g: BaseGeometry) -> float:
    return to_m(g).length


def distance_m(a: BaseGeometry, b: BaseGeometry) -> float:
    return to_m(a).distance(to_m(b))


def lines_from_ways(ways: list[list[tuple[float, float]]]) -> list[LineString]:
    merged = linemerge(MultiLineString([LineString(w) for w in ways if len(w) >= 2]))
    parts = list(merged.geoms) if isinstance(merged, MultiLineString) else [merged]
    return sorted(parts, key=lambda l: -l.length)


def junction(road_lines: list[LineString], soi_lines: list[LineString]) -> tuple[Point, float]:
    """Point on the main road closest to the soi, and the gap in metres between them."""
    road = to_m(MultiLineString(road_lines))
    soi = to_m(MultiLineString(soi_lines))
    on_road, on_soi = nearest_points(road, soi)
    return to_deg(on_road), on_road.distance(on_soi)


def segment_between(road_lines: list[LineString], a: Point, b: Point) -> LineString:
    """Cut the road line that best fits both points between their projections."""
    best = min(road_lines, key=lambda l: distance_m(l, a) + distance_m(l, b))
    lm = to_m(best)
    da, db = lm.project(to_m(a)), lm.project(to_m(b))
    seg = substring(lm, min(da, db), max(da, db))
    if seg.geom_type == "Point":
        seg = LineString([seg, seg])
    return to_deg(seg)


def buffer_m(g: BaseGeometry, metres: float) -> BaseGeometry:
    return to_deg(to_m(g).buffer(metres))


def to_geojson(g: BaseGeometry) -> dict:
    return mapping(g)


def from_geojson(d: dict) -> BaseGeometry:
    return shape(d)
