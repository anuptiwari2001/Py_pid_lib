"""Shape clustering, geometric feature extraction and shared symbol vocabulary.

Standard-specific libraries (pid-pip, pid-iso) turn a cluster of primitives into
``SymbolFeatures`` and then apply *their own* rule set. The rules are heuristics
over simple geometry; tune thresholds for your drawings or supply your own rules.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from .geometry import (Shape, dist, is_zigzag, line_angle_deg, point_segment_distance,
                       polygon_area, segments_cross_strict)
from .models import BBox, EquipmentType, Point


class SymbolType(str, Enum):
    # valves
    VALVE = "valve"
    GATE_VALVE = "gate_valve"
    GLOBE_VALVE = "globe_valve"
    CHECK_VALVE = "check_valve"
    CONTROL_VALVE = "control_valve"
    PSV = "psv"
    # rotating
    PUMP = "pump"
    CENTRIFUGAL_PUMP = "centrifugal_pump"
    RECIPROCATING_PUMP = "reciprocating_pump"
    CENTRIFUGAL_COMPRESSOR = "centrifugal_compressor"
    # static
    VERTICAL_DRUM = "vertical_drum"
    HORIZONTAL_DRUM = "horizontal_drum"
    COLUMN = "column"
    TRAYED_COLUMN = "trayed_column"
    PACKED_COLUMN = "packed_column"
    CONE_ROOF_TANK = "cone_roof_tank"
    SHELL_TUBE_EXCHANGER = "shell_tube_exchanger"
    KETTLE_REBOILER = "kettle_reboiler"
    AIR_COOLER = "air_cooler"
    UNKNOWN = "unknown"


VALVE_SYMBOLS = {SymbolType.VALVE, SymbolType.GATE_VALVE, SymbolType.GLOBE_VALVE,
                 SymbolType.CHECK_VALVE, SymbolType.CONTROL_VALVE, SymbolType.PSV}

SYMBOL_EQUIPMENT_TYPE: dict[SymbolType, EquipmentType] = {
    SymbolType.PUMP: EquipmentType.PUMP,
    SymbolType.CENTRIFUGAL_PUMP: EquipmentType.PUMP,
    SymbolType.RECIPROCATING_PUMP: EquipmentType.PUMP,
    SymbolType.CENTRIFUGAL_COMPRESSOR: EquipmentType.COMPRESSOR,
    SymbolType.VERTICAL_DRUM: EquipmentType.VESSEL,
    SymbolType.HORIZONTAL_DRUM: EquipmentType.VESSEL,
    SymbolType.COLUMN: EquipmentType.COLUMN,
    SymbolType.TRAYED_COLUMN: EquipmentType.COLUMN,
    SymbolType.PACKED_COLUMN: EquipmentType.COLUMN,
    SymbolType.CONE_ROOF_TANK: EquipmentType.TANK,
    SymbolType.SHELL_TUBE_EXCHANGER: EquipmentType.HEAT_EXCHANGER,
    SymbolType.KETTLE_REBOILER: EquipmentType.HEAT_EXCHANGER,
    SymbolType.AIR_COOLER: EquipmentType.HEAT_EXCHANGER,
}

# Conventional tag-prefix -> equipment type (used when the symbol is not recognised)
TAG_PREFIX_EQUIPMENT_TYPE = {
    "P": EquipmentType.PUMP, "K": EquipmentType.COMPRESSOR, "C": EquipmentType.COLUMN,
    "V": EquipmentType.VESSEL, "D": EquipmentType.VESSEL, "E": EquipmentType.HEAT_EXCHANGER,
    "H": EquipmentType.HEAT_EXCHANGER, "T": EquipmentType.TANK,
}


@dataclass
class Recognition:
    symbol: SymbolType
    confidence: float
    bbox: BBox
    shapes: list[Shape]


@dataclass
class Bowtie:
    center: Point
    bbox: BBox
    tri_area: float

    @property
    def width(self) -> float:
        return self.bbox.width

    @property
    def height(self) -> float:
        return self.bbox.height


@dataclass
class SymbolFeatures:
    bbox: BBox
    n_shapes: int = 0
    n_circles: int = 0
    n_arcs: int = 0
    n_triangles: int = 0          # triangles that are NOT part of the valve bow-tie
    n_rects: int = 0
    n_hexagons: int = 0
    n_diamonds: int = 0
    n_lines: int = 0
    n_polylines: int = 0
    bowtie: Optional[Bowtie] = None
    has_zigzag: bool = False
    has_tangent_outlet: bool = False
    center_dot: bool = False
    center_ring: bool = False
    has_vertical_bar: bool = False
    has_arrow: bool = False
    has_dome: bool = False
    has_chevron_in_circle: bool = False
    has_inner_rect_in_circle: bool = False
    has_roof_triangle: bool = False
    n_inner_horizontal_lines: int = 0
    n_diagonal_lines: int = 0
    circle_radius_ratio: float = 1.0

    @property
    def has_bowtie(self) -> bool:
        return self.bowtie is not None

    @property
    def aspect(self) -> float:
        return self.bbox.height / self.bbox.width if self.bbox.width else 0.0

    @property
    def has_capsule_outline(self) -> bool:
        return self.n_arcs >= 2 and self.n_lines >= 2


# ---------------------------------------------------------------- clustering
def cluster_shapes(shapes: list[Shape], gap: float = 0.0) -> list[list[Shape]]:
    """Group shapes whose bounding boxes touch/overlap (after inflating by ``gap``)."""
    n = len(shapes)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    boxes = [s.bbox.inflate(gap / 2) for s in shapes]
    for i in range(n):
        for j in range(i + 1, n):
            if boxes[i].intersects(boxes[j]):
                parent[find(i)] = find(j)
    groups: dict[int, list[Shape]] = {}
    for i, s in enumerate(shapes):
        groups.setdefault(find(i), []).append(s)
    return list(groups.values())


def estimate_pipe_min_length(shapes: list[Shape], factor: float = 2.5) -> float:
    """Heuristic: lines longer than ``factor`` x the median closed-shape size are pipes,
    shorter ones are symbol internals. Override per drawing set when needed."""
    import statistics
    sizes = [max(s.bbox.width, s.bbox.height) for s in shapes if s.kind in ("circle", "polygon", "arc")]
    return factor * statistics.median(sizes) if sizes else 0.0


# ------------------------------------------------------------ feature helpers
def _centroid(pts: list[Point]) -> Point:
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def _find_bowtie(tris: list[Shape], quads: list[Shape], tol: float):
    for i in range(len(tris)):
        for j in range(i + 1, len(tris)):
            vi, vj = tris[i].vertices, tris[j].vertices
            for a in vi:
                for b in vj:
                    if dist(a, b) <= tol:
                        ci, cj = _centroid(vi), _centroid(vj)
                        if (ci[0] - a[0]) * (cj[0] - a[0]) + (ci[1] - a[1]) * (cj[1] - a[1]) < 0:
                            box = tris[i].bbox.union(tris[j].bbox)
                            return (Bowtie(a, box, polygon_area(vi)), {id(tris[i]), id(tris[j])})
    for q in quads:      # single self-crossing quadrilateral drawn as a bow-tie
        v = q.vertices
        if (segments_cross_strict(v[0], v[1], v[2], v[3])
                or segments_cross_strict(v[1], v[2], v[3], v[0])):
            return Bowtie(_centroid(v), q.bbox, polygon_area(v) / 2), {id(q)}
    return None, set()


def extract_features(shapes: list[Shape], tol: Optional[float] = None) -> SymbolFeatures:
    box = shapes[0].bbox
    for s in shapes[1:]:
        box = box.union(s.bbox)
    size = max(box.width, box.height) or 1.0
    tol = tol or 0.04 * size
    f = SymbolFeatures(bbox=box, n_shapes=len(shapes))

    cls = [(s, s.shape_class) for s in shapes]
    circles = [s for s, c in cls if c == "circle"]
    arcs = [s for s, c in cls if c == "arc"]
    tris = [s for s, c in cls if c == "triangle"]
    rects = [s for s, c in cls if c == "rect"]
    quads = [s for s, c in cls if c == "quad"]
    lines = [s for s, c in cls if c == "line"]
    polylines = [s for s, c in cls if c == "polyline"]

    bow, bow_ids = _find_bowtie(tris, quads, tol)
    free_tris = [t for t in tris if id(t) not in bow_ids]
    f.bowtie = bow
    f.n_circles, f.n_arcs, f.n_triangles = len(circles), len(arcs), len(free_tris)
    f.n_rects, f.n_lines, f.n_polylines = len(rects), len(lines), len(polylines)
    f.n_hexagons = sum(1 for _, c in cls if c == "hexagon")
    f.n_diamonds = sum(1 for _, c in cls if c == "diamond")
    f.has_zigzag = any(is_zigzag(p.points) for p in polylines)
    if len(circles) >= 2:
        radii = sorted(c.radius for c in circles)
        f.circle_radius_ratio = radii[-1] / radii[0] if radii[0] else 1.0

    # tangential outlet (centrifugal pump casing)
    for c in circles:
        for l in lines:
            ends = ((l.points[0], l.points[-1]), (l.points[-1], l.points[0]))
            for p, q in ends:
                if abs(dist(p, c.center) - c.radius) <= tol:
                    dx, dy = q[0] - p[0], q[1] - p[1]
                    rx, ry = p[0] - c.center[0], p[1] - c.center[1]
                    L, R = math.hypot(dx, dy), math.hypot(rx, ry)
                    if L >= 0.5 * c.radius and R > 0 and abs(dx * rx + dy * ry) / (L * R) < 0.25:
                        f.has_tangent_outlet = True

    # chevron / inner rectangle inside a circle
    for c in circles:
        for p in polylines:
            v = p.points
            if len(v) == 3 and all(dist(x, c.center) <= c.radius for x in v):
                a = (v[0][0] - v[1][0], v[0][1] - v[1][1])
                b = (v[2][0] - v[1][0], v[2][1] - v[1][1])
                na, nb = math.hypot(*a), math.hypot(*b)
                if na and nb:
                    ang = math.degrees(math.acos(max(-1, min(1, (a[0] * b[0] + a[1] * b[1]) / (na * nb)))))
                    if ang < 140:
                        f.has_chevron_in_circle = True
        for r in rects:
            if all(dist(x, c.center) <= c.radius for x in r.vertices):
                f.has_inner_rect_in_circle = True

    # roof triangle on top of a rectangle (cone-roof tank)
    for t in free_tris:
        tb = t.bbox
        for r in rects:
            rb = r.bbox
            if (rb.width and abs(tb.y_min - rb.y_max) <= tol and 0.8 <= tb.width / rb.width <= 1.3
                    and abs(tb.center[0] - rb.center[0]) <= 2 * tol):
                f.has_roof_triangle = True

    # line orientation statistics
    y_lo, y_hi = box.y_min + 0.08 * box.height, box.y_max - 0.08 * box.height
    for l in lines:
        p, q = l.points[0], l.points[-1]
        if dist(p, q) == 0:
            continue
        ang = line_angle_deg(p, q)
        if ang <= 8 or ang >= 172:
            if y_lo < p[1] < y_hi and y_lo < q[1] < y_hi:
                f.n_inner_horizontal_lines += 1
        elif 20 <= ang <= 70 or 110 <= ang <= 160:
            f.n_diagonal_lines += 1

    if bow is not None:
        _bowtie_features(f, bow, circles, lines, arcs, free_tris, tol)
    return f


def _bowtie_features(f, bow, circles, lines, arcs, free_tris, tol):
    cx, cy = bow.center
    for c in circles:
        if dist(c.center, bow.center) <= tol:
            if bow.width and 2 * c.radius / bow.width <= 0.25:
                f.center_dot = True
            else:
                f.center_ring = True
    span = 0.2 * max(bow.width, bow.height)
    for l in lines:
        p, q = l.points[0], l.points[-1]
        if (point_segment_distance(bow.center, p, q) <= tol
                and dist(p, bow.center) >= span and dist(q, bow.center) >= span):
            head = any(t.bbox.width and polygon_area(t.vertices) <= 0.35 * bow.tri_area
                       and any(dist(v, e) <= 2 * tol for v in t.vertices for e in (p, q))
                       for t in free_tris)
            if head:
                f.has_arrow = True
            elif abs(p[0] - q[0]) <= 0.1 * abs(p[1] - q[1]):
                f.has_vertical_bar = True
    for a in arcs:
        ab = a.bbox
        if ab.y_min >= cy - tol and abs(ab.center[0] - cx) <= 0.3 * bow.width:
            f.has_dome = True


# ----------------------------------------------------- shared vessel-like rules
def recognize_vessel_like(f: SymbolFeatures) -> SymbolType:
    """Static equipment (vessels, columns, tanks, exchangers). Used by PIP and ISO."""
    has_rect = f.n_rects >= 1
    if f.has_roof_triangle and has_rect:
        return SymbolType.CONE_ROOF_TANK
    if f.n_circles >= 2 and f.circle_radius_ratio >= 1.4 and (f.has_zigzag or f.n_inner_horizontal_lines >= 2):
        return SymbolType.KETTLE_REBOILER
    if has_rect and f.n_diagonal_lines >= 2 and f.aspect < 1.5:
        return SymbolType.AIR_COOLER
    outline = has_rect or f.has_capsule_outline or f.n_circles >= 1
    if outline and f.has_zigzag:
        return SymbolType.SHELL_TUBE_EXCHANGER
    if has_rect and f.n_inner_horizontal_lines >= 2 and f.aspect <= 0.9:
        return SymbolType.SHELL_TUBE_EXCHANGER
    if has_rect or f.has_capsule_outline:
        if f.aspect >= 2.5:
            if f.n_inner_horizontal_lines >= 3:
                return SymbolType.TRAYED_COLUMN
            if f.n_diagonal_lines >= 3:
                return SymbolType.PACKED_COLUMN
            return SymbolType.COLUMN
        if f.aspect >= 1.2:
            return SymbolType.VERTICAL_DRUM
        if f.aspect <= 0.83:
            return SymbolType.HORIZONTAL_DRUM
    return SymbolType.UNKNOWN
