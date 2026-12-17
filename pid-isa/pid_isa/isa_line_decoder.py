"""ISA-5.1/5.3 signal line decoder."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pid_core.geometry import (Shape, dist, line_angle_deg, point_polyline_distance,
                               segments_cross_strict, turn_signs)
from pid_core.models import SignalType


def decode_signal_line(style: str = "solid", slashes: int = 0, x_markers: int = 0,
                       bubble_markers: int = 0, wavy: bool = False) -> SignalType:
    """Map line graphics to a signal type (priority: wavy > data link > capillary > style)."""
    if wavy:
        return SignalType.ELECTROMAGNETIC           # wavy: electromagnetic / sonic / wireless
    if bubble_markers:
        return SignalType.DATA_LINK                 # circles/hexagons on line: software / DCS link
    if x_markers:
        return SignalType.CAPILLARY                 # X markers: capillary / filled thermal system
    if style == "dashed":
        return SignalType.ELECTRICAL                # dashed: electrical / electronic
    if slashes >= 2:
        return SignalType.PNEUMATIC                 # solid + //
    if slashes == 1:
        return SignalType.HYDRAULIC                 # solid + /
    return SignalType.PROCESS                       # plain solid


@dataclass
class ClassifiedLine:
    shape: Shape
    signal_type: SignalType
    slashes: int = 0
    x_markers: int = 0
    bubble_markers: int = 0
    markers: set = field(default_factory=set)       # id() of consumed marker shapes


def _is_wavy(s: Shape) -> bool:
    if "WAV" in s.linetype.upper():
        return True
    if s.kind != "polyline" or len(s.points) < 6:
        return False
    signs = turn_signs(s.points)
    return sum(1 for i in range(len(signs) - 1) if signs[i] != signs[i + 1]) >= 3


def _crosses(m: Shape, main: Shape) -> bool:
    a, b = m.points[0], m.points[-1]
    return any(segments_cross_strict(a, b, main.points[i], main.points[i + 1])
               for i in range(len(main.points) - 1))


def _group(markers: list[Shape], eps: float) -> list[list[Shape]]:
    groups: list[list[Shape]] = []
    for m in markers:
        mid = ((m.points[0][0] + m.points[-1][0]) / 2, (m.points[0][1] + m.points[-1][1]) / 2)
        for g in groups:
            if any(dist(mid, ((o.points[0][0] + o.points[-1][0]) / 2,
                              (o.points[0][1] + o.points[-1][1]) / 2)) <= eps for o in g):
                g.append(m)
                break
        else:
            groups.append([m])
    return groups


def classify_all_lines(shapes: list[Shape], exclude=frozenset(), marker_ratio: float = 0.25
                       ) -> list[ClassifiedLine]:
    cand = sorted((s for s in shapes if s.kind in ("line", "polyline") and id(s) not in exclude),
                  key=lambda s: -s.length)
    markers_pool = [s for s in cand if s.kind == "line"]
    circ = [s for s in shapes if s.shape_class in ("circle", "hexagon")]
    consumed: set[int] = set()
    out: list[ClassifiedLine] = []
    for s in cand:
        if id(s) in consumed:
            continue
        max_m = marker_ratio * s.length
        mk = [m for m in markers_pool if m is not s and id(m) not in consumed
              and 0 < m.length <= max_m and _crosses(m, s)]
        slashes = x_markers = 0
        if mk:
            eps = 1.0 * max(m.length for m in mk)
            for grp in _group(mk, eps):
                angs = [line_angle_deg(m.points[0], m.points[-1]) for m in grp]
                if len(grp) >= 2 and max(angs) - min(angs) >= 25:
                    x_markers += 1
                else:
                    slashes = max(slashes, len(grp))
        bub = 0
        for c in circ:
            r = c.radius if c.kind == "circle" else max(c.bbox.width, c.bbox.height) / 2
            ctr = c.center if c.kind == "circle" else c.bbox.center
            if (2 * r <= max_m and point_polyline_distance(ctr, s.points) <= 0.3 * r
                    and dist(ctr, s.points[0]) > 1.5 * r and dist(ctr, s.points[-1]) > 1.5 * r):
                bub += 1
        style = "dashed" if s.is_dashed else "solid"
        stype = decode_signal_line(style, slashes, x_markers, bub, _is_wavy(s))
        ids = {id(m) for m in mk}
        consumed |= ids | {id(s)}
        out.append(ClassifiedLine(s, stype, slashes, x_markers, bub, ids))
    return out
