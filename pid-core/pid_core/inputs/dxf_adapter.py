"""DXF (CAD vector) -> DrawingGeometry using ezdxf."""
from __future__ import annotations

from ..geometry import DrawingGeometry, Shape, TextItem


def _linetype(e, doc) -> str:
    lt = (e.dxf.get("linetype", "BYLAYER") or "BYLAYER").upper()
    if lt == "BYLAYER":
        try:
            lt = doc.layers.get(e.dxf.layer).dxf.linetype.upper()
        except Exception:
            lt = "CONTINUOUS"
    if lt == "BYBLOCK":
        lt = "CONTINUOUS"
    return lt


def _weight(e):
    w = e.dxf.get("lineweight", -1)
    return w / 100.0 if isinstance(w, int) and w >= 0 else None


def _convert(e, doc, geom: DrawingGeometry, depth: int = 0) -> None:
    t = e.dxftype()
    common = dict(linetype=_linetype(e, doc), lineweight=_weight(e), layer=e.dxf.get("layer", ""))
    if t == "LINE":
        s, d = e.dxf.start, e.dxf.end
        geom.shapes.append(Shape("line", [(s.x, s.y), (d.x, d.y)], **common))
    elif t == "CIRCLE":
        c = e.dxf.center
        geom.shapes.append(Shape("circle", center=(c.x, c.y), radius=e.dxf.radius, **common))
    elif t == "ARC":
        c = e.dxf.center
        geom.shapes.append(Shape("arc", center=(c.x, c.y), radius=e.dxf.radius,
                                 start_angle=e.dxf.start_angle, end_angle=e.dxf.end_angle, **common))
    elif t == "LWPOLYLINE":
        pts = [(p[0], p[1]) for p in e.get_points("xy")]
        geom.shapes.append(Shape("polygon" if e.closed else "polyline", pts, **common))
    elif t == "POLYLINE":
        pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
        geom.shapes.append(Shape("polygon" if e.is_closed else "polyline", pts, **common))
    elif t == "SOLID":
        v = [(p.x, p.y) for p in e.vertices()]
        if len(v) == 4:                       # SOLID stores vertices 3 and 4 swapped
            v[2], v[3] = v[3], v[2]
        if len(v) == 4 and v[2] == v[3]:
            v = v[:3]
        geom.shapes.append(Shape("polygon", v, **common))
    elif t == "TEXT":
        pos = e.dxf.align_point if (e.dxf.halign or e.dxf.valign) and e.dxf.hasattr("align_point") else e.dxf.insert
        geom.texts.append(TextItem(e.dxf.text.strip(), (pos.x, pos.y), e.dxf.get("height", 1.0),
                                   e.dxf.get("rotation", 0.0), common["layer"]))
    elif t == "MTEXT":
        p = e.dxf.insert
        geom.texts.append(TextItem(e.plain_text().strip(), (p.x, p.y), e.dxf.get("char_height", 1.0),
                                   layer=common["layer"]))
    elif t == "ATTRIB":
        p = e.dxf.insert
        geom.texts.append(TextItem(e.dxf.text.strip(), (p.x, p.y), e.dxf.get("height", 1.0),
                                   layer=common["layer"]))
    elif t == "INSERT" and depth < 5:
        for att in e.attribs:
            _convert(att, doc, geom, depth + 1)
        for ve in e.virtual_entities():
            _convert(ve, doc, geom, depth + 1)


def load_dxf(path: str, **_) -> DrawingGeometry:
    import ezdxf
    doc = ezdxf.readfile(path)
    geom = DrawingGeometry(source=path, units=str(doc.units))
    for e in doc.modelspace():
        try:
            _convert(e, doc, geom)
        except Exception as exc:     # keep going on exotic entities
            geom.warnings.append(f"DXF {e.dxftype()} skipped: {exc}")
    return geom
