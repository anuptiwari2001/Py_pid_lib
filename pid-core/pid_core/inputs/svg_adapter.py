"""SVG -> DrawingGeometry. y is flipped so that +y is up. Only ``translate()``
transforms are honoured; paths need the optional ``svgpathtools`` package."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..geometry import DrawingGeometry, Shape, TextItem

_NUM = re.compile(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _f(v, default=0.0) -> float:
    if v is None:
        return default
    m = _NUM.search(v)
    return float(m.group()) if m else default


def _style(el) -> dict:
    d = {}
    for part in (el.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip()] = v.strip()
    for k in ("stroke-dasharray", "stroke-width"):
        if el.get(k):
            d[k] = el.get(k)
    return d


def _translate(el):
    m = re.search(r"translate\(\s*(-?[\d.]+)[ ,]*(-?[\d.]+)?", el.get("transform") or "")
    return (float(m.group(1)), float(m.group(2) or 0)) if m else (0.0, 0.0)


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def load_svg(path: str, **_) -> DrawingGeometry:
    root = ET.parse(path).getroot()
    geom = DrawingGeometry(source=path)
    try:
        from svgpathtools import parse_path
    except ImportError:
        parse_path = None

    def walk(el, ox, oy):
        dx, dy = _translate(el)
        ox, oy = ox + dx, oy + dy
        st = _style(el)
        dash = st.get("stroke-dasharray", "none")
        common = dict(linetype="DASHED" if dash not in ("none", "", "0") else "CONTINUOUS",
                      lineweight=_f(st.get("stroke-width"), None) if "stroke-width" in st else None)
        tag = _tag(el)
        P = lambda x, y: (x + ox, -(y + oy))
        if tag == "line":
            geom.shapes.append(Shape("line", [P(_f(el.get("x1")), _f(el.get("y1"))),
                                              P(_f(el.get("x2")), _f(el.get("y2")))], **common))
        elif tag in ("polyline", "polygon"):
            nums = [float(x) for x in _NUM.findall(el.get("points") or "")]
            pts = [P(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            geom.shapes.append(Shape("polygon" if tag == "polygon" else "polyline", pts, **common))
        elif tag == "rect":
            x, y, w, h = (_f(el.get(k)) for k in ("x", "y", "width", "height"))
            geom.shapes.append(Shape("polygon", [P(x, y), P(x + w, y), P(x + w, y + h), P(x, y + h)], **common))
        elif tag == "circle":
            c = P(_f(el.get("cx")), _f(el.get("cy")))
            geom.shapes.append(Shape("circle", center=c, radius=_f(el.get("r")), **common))
        elif tag == "ellipse":
            c = P(_f(el.get("cx")), _f(el.get("cy")))
            geom.shapes.append(Shape("circle", center=c, radius=(_f(el.get("rx")) + _f(el.get("ry"))) / 2, **common))
        elif tag == "path":
            if parse_path is None:
                geom.warnings.append("SVG <path> skipped: install svgpathtools")
            else:
                for sub in parse_path(el.get("d") or "").continuous_subpaths():
                    pts = []
                    for seg in sub:
                        n = 1 if type(seg).__name__ == "Line" else 10
                        pts += [seg.point(i / n) for i in range(0 if not pts else 1, n + 1)]
                    pp = [P(p.real, p.imag) for p in pts]
                    if len(pp) == 2:
                        geom.shapes.append(Shape("line", pp, **common))
                    else:
                        geom.shapes.append(Shape("polygon" if sub.isclosed() else "polyline", pp, **common))
        elif tag == "text":
            content = "".join(el.itertext()).strip()
            if content:
                geom.texts.append(TextItem(content, P(_f(el.get("x")), _f(el.get("y"))),
                                           _f(el.get("font-size") or st.get("font-size"), 1.0)))
            return
        for child in el:
            walk(child, ox, oy)

    walk(root, 0.0, 0.0)
    return geom
