"""Format-independent drawing geometry (y axis points UP)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Optional

from .models import BBox, Point


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_segment_distance(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return dist(p, (a[0] + t * dx, a[1] + t * dy))


def point_polyline_distance(p: Point, pts: list[Point]) -> float:
    if len(pts) == 1:
        return dist(p, pts[0])
    return min(point_segment_distance(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_cross_strict(a: Point, b: Point, c: Point, d: Point) -> bool:
    """True if segment ab properly crosses segment cd (touching does not count)."""
    o1, o2 = _orient(a, b, c), _orient(a, b, d)
    o3, o4 = _orient(c, d, a), _orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


def polyline_length(pts: list[Point]) -> float:
    return sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def polygon_area(pts: list[Point]) -> float:
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def line_angle_deg(p: Point, q: Point) -> float:
    """Undirected angle in [0, 180)."""
    return math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180


def turn_signs(pts: list[Point]) -> list[bool]:
    out = []
    for i in range(1, len(pts) - 1):
        cr = _orient(pts[i - 1], pts[i], pts[i + 1])
        if abs(cr) > 1e-9:
            out.append(cr > 0)
    return out


def is_zigzag(pts: list[Point], min_vertices: int = 5) -> bool:
    """Open polyline whose turn direction alternates at every vertex."""
    if len(pts) < min_vertices:
        return False
    signs = turn_signs(pts)
    if len(signs) != len(pts) - 2:
        return False
    return all(signs[i] != signs[i + 1] for i in range(len(signs) - 1))


@dataclass
class Shape:
    """kind: line | polyline | polygon | circle | arc  (rect is treated as polygon)."""
    kind: str
    points: list[Point] = field(default_factory=list)
    center: Optional[Point] = None
    radius: float = 0.0
    start_angle: float = 0.0     # degrees, CCW (arcs)
    end_angle: float = 0.0
    linetype: str = "CONTINUOUS"
    lineweight: Optional[float] = None   # mm
    layer: str = ""
    props: dict = field(default_factory=dict)

    # ---- geometry -------------------------------------------------------
    def arc_points(self, n: int = 24) -> list[Point]:
        a0, a1 = self.start_angle, self.end_angle
        if a1 <= a0:
            a1 += 360.0
        cx, cy = self.center
        return [(cx + self.radius * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                 cy + self.radius * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
                for i in range(n + 1)]

    @property
    def bbox(self) -> BBox:
        if self.kind == "circle":
            cx, cy = self.center
            return BBox(cx - self.radius, cy - self.radius, cx + self.radius, cy + self.radius)
        if self.kind == "arc":
            return BBox.from_points(self.arc_points())
        return BBox.from_points(self.points)

    @property
    def length(self) -> float:
        if self.kind in ("line", "polyline"):
            return polyline_length(self.points)
        return 0.0

    @property
    def vertices(self) -> list[Point]:
        pts = list(self.points)
        if len(pts) > 1 and dist(pts[0], pts[-1]) < 1e-9:
            pts = pts[:-1]
        return pts

    @property
    def is_dashed(self) -> bool:
        name = self.linetype.upper()
        return any(k in name for k in ("DASH", "HIDDEN", "PHANTOM", "DOT", "CENTER"))

    @property
    def shape_class(self) -> str:
        """Coarse classification: circle, arc, line, polyline, triangle, rect,
        diamond, quad, hexagon, polygon."""
        if self.kind in ("circle", "arc", "line", "polyline"):
            return self.kind
        v = self.vertices
        n = len(v)
        if n == 3:
            return "triangle"
        if n == 4:
            return _classify_quad(v)
        if n == 6:
            return "hexagon"
        return "polygon"


def _classify_quad(v: list[Point]) -> str:
    b = BBox.from_points(v)
    w, h = b.width, b.height
    if w == 0 or h == 0:
        return "quad"
    tx, ty = 0.05 * w, 0.05 * h
    corners = [(b.x_min, b.y_min), (b.x_min, b.y_max), (b.x_max, b.y_min), (b.x_max, b.y_max)]
    if all(any(abs(p[0] - c[0]) <= tx and abs(p[1] - c[1]) <= ty for c in corners) for p in v):
        return "rect"
    cx, cy = b.center
    mids = [(b.x_min, cy), (b.x_max, cy), (cx, b.y_min), (cx, b.y_max)]
    if all(any(abs(p[0] - m[0]) <= tx and abs(p[1] - m[1]) <= ty for m in mids) for p in v):
        return "diamond"
    return "quad"


@dataclass
class TextItem:
    text: str
    position: Point                 # lower-left of the text
    height: float = 1.0
    rotation: float = 0.0
    layer: str = ""

    @property
    def bbox(self) -> BBox:
        w = max(len(self.text), 1) * self.height * 0.6
        return BBox(self.position[0], self.position[1],
                    self.position[0] + w, self.position[1] + self.height)

    @property
    def center(self) -> Point:
        return self.bbox.center


@dataclass
class DrawingGeometry:
    shapes: list[Shape] = field(default_factory=list)
    texts: list[TextItem] = field(default_factory=list)
    source: str = ""
    units: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def bbox(self) -> Optional[BBox]:
        boxes = [s.bbox for s in self.shapes] + [t.bbox for t in self.texts]
        if not boxes:
            return None
        out = boxes[0]
        for b in boxes[1:]:
            out = out.union(b)
        return out

    def texts_in(self, bbox: BBox) -> list[TextItem]:
        return [t for t in self.texts if bbox.contains(t.center)]

    def default_tolerance(self, ratio: float = 0.005) -> float:
        b = self.bbox
        return ratio * max(b.width, b.height) if b else 1e-6
