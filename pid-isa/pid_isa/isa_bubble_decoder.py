"""ISA-5.1 instrument bubble decoder: location / function from bubble graphics."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pid_core.geometry import DrawingGeometry, Shape, TextItem, dist
from pid_core.models import BBox, InstrumentLocation, Point


def decode_bubble_descriptor(outer: str, inner: Optional[str] = None,
                             line: Optional[str] = None) -> tuple[InstrumentLocation, str]:
    """Map a bubble's graphic description to (location, description).

    outer: 'circle' | 'hexagon' | 'square'
    inner: None | 'diamond' | 'hexagon'
    line : None | 'solid' | 'dashed'   (horizontal bar through a circle)
    """
    if outer == "circle":
        if inner in ("diamond", "hexagon"):
            return InstrumentLocation.DCS, "Shared display / shared control (DCS)"
        if line == "solid":
            return InstrumentLocation.PANEL, "Panel / control-room mounted, accessible"
        if line == "dashed":
            return InstrumentLocation.BEHIND_PANEL, "Behind panel / not normally accessible"
        return InstrumentLocation.FIELD, "Field mounted"
    if outer == "hexagon":
        return InstrumentLocation.COMPUTER, "Computer function"
    if outer == "square" and inner == "diamond":
        return InstrumentLocation.PLC, "Programmable logic controller function"
    return InstrumentLocation.UNKNOWN, "Unrecognised bubble"


@dataclass
class Bubble:
    outer: Shape
    location: InstrumentLocation
    description: str
    bbox: BBox
    center: Point
    inner_kind: Optional[str] = None
    bar: Optional[Shape] = None
    consumed: set = field(default_factory=set)       # id() of shapes that belong to the bubble
    texts: list[TextItem] = field(default_factory=list)


def detect_bubbles(geom: DrawingGeometry, tol_ratio: float = 0.1) -> list[Bubble]:
    shapes = geom.shapes
    circles = [s for s in shapes if s.shape_class == "circle"]
    hexes = [s for s in shapes if s.shape_class == "hexagon"]
    diamonds = [s for s in shapes if s.shape_class == "diamond"]
    squares = [s for s in shapes if s.shape_class == "rect"]
    lines = [s for s in shapes if s.kind == "line"]
    used: set[int] = set()
    bubbles: list[Bubble] = []

    for c in sorted(circles, key=lambda s: s.radius):
        r, (cx, cy) = c.radius, c.center
        inner_shape = next((p for p in diamonds + hexes if id(p) not in used
                            and all(dist(v, c.center) <= r * 1.02 for v in p.vertices)), None)
        inner = inner_shape.shape_class if inner_shape else None
        bar = None
        if inner_shape is None:
            for l in lines:
                p, q = l.points[0], l.points[-1]
                if (abs(p[1] - q[1]) <= tol_ratio * r and abs(p[1] - cy) <= 0.25 * r
                        and abs(p[0] - q[0]) >= 1.6 * r
                        and min(p[0], q[0]) >= cx - 1.3 * r and max(p[0], q[0]) <= cx + 1.3 * r):
                    bar = l
                    break
        loc, desc = decode_bubble_descriptor("circle", inner, None if bar is None else
                                             ("dashed" if bar.is_dashed else "solid"))
        consumed = {id(c)} | ({id(inner_shape)} if inner_shape else set()) | ({id(bar)} if bar else set())
        used |= consumed
        bubbles.append(Bubble(c, loc, desc, c.bbox, c.center, inner, bar, consumed))

    for sq in squares:                      # diamond inside square = PLC
        d = next((p for p in diamonds if id(p) not in used and all(sq.bbox.contains(v) for v in p.vertices)), None)
        if d:
            loc, desc = decode_bubble_descriptor("square", "diamond")
            used |= {id(sq), id(d)}
            bubbles.append(Bubble(sq, loc, desc, sq.bbox, sq.bbox.center, "diamond", None, {id(sq), id(d)}))

    for hx in hexes:                        # stand-alone hexagon = computer function
        if id(hx) in used:
            continue
        loc, desc = decode_bubble_descriptor("hexagon")
        used.add(id(hx))
        bubbles.append(Bubble(hx, loc, desc, hx.bbox, hx.bbox.center, None, None, {id(hx)}))

    for b in bubbles:
        b.texts = geom.texts_in(b.bbox)
    return bubbles
