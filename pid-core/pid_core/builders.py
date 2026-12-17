"""Small helpers to build geometry programmatically (tests, demos, custom adapters)."""
from __future__ import annotations

from .geometry import Shape, TextItem
from .models import Point


def line(p: Point, q: Point, linetype: str = "CONTINUOUS", weight=None) -> Shape:
    return Shape("line", [p, q], linetype=linetype, lineweight=weight)


def polyline(pts, closed: bool = False, linetype: str = "CONTINUOUS", weight=None) -> Shape:
    return Shape("polygon" if closed else "polyline", list(pts), linetype=linetype, lineweight=weight)


def circle(c: Point, r: float, linetype: str = "CONTINUOUS") -> Shape:
    return Shape("circle", center=c, radius=r, linetype=linetype)


def arc(c: Point, r: float, a0: float, a1: float) -> Shape:
    return Shape("arc", center=c, radius=r, start_angle=a0, end_angle=a1)


def polygon(pts) -> Shape:
    return Shape("polygon", list(pts))


def triangle(a: Point, b: Point, c: Point) -> Shape:
    return Shape("polygon", [a, b, c])


def rect(x0: float, y0: float, x1: float, y1: float) -> Shape:
    return Shape("polygon", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def hexagon(cx: float, cy: float, r: float) -> Shape:
    import math
    return Shape("polygon", [(cx + r * math.cos(math.radians(60 * i)),
                              cy + r * math.sin(math.radians(60 * i))) for i in range(6)])


def diamond(cx: float, cy: float, r: float) -> Shape:
    return Shape("polygon", [(cx + r, cy), (cx, cy + r), (cx - r, cy), (cx, cy - r)])


def text(s: str, x: float, y: float, h: float = 1.0) -> TextItem:
    return TextItem(s, (x, y), h)


def bowtie(cx: float, cy: float, w: float, h: float) -> list[Shape]:
    """Two triangles meeting at their apex (valve body)."""
    return [triangle((cx - w / 2, cy - h / 2), (cx - w / 2, cy + h / 2), (cx, cy)),
            triangle((cx + w / 2, cy + h / 2), (cx + w / 2, cy - h / 2), (cx, cy))]


def zigzag(x0: float, y0: float, x1: float, amp: float, n: int = 6) -> Shape:
    pts = [(x0 + (x1 - x0) * i / n, y0 + (amp if i % 2 else -amp)) for i in range(n + 1)]
    return Shape("polyline", pts)
