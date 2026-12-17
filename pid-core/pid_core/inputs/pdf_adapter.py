"""Vector PDF -> DrawingGeometry using PyMuPDF (``pip install pymupdf``).
Raster/scanned PDFs have no vector content: rasterise and use ``inputs.ocr``."""
from __future__ import annotations

from ..geometry import DrawingGeometry, Shape, TextItem


def load_pdf(path: str, page: int = 0, **_) -> DrawingGeometry:
    try:
        import pymupdf as fitz  # PyMuPDF
    except ImportError as exc:
        raise ImportError("PDF input needs PyMuPDF: pip install pymupdf") from exc

    doc = fitz.open(path)
    pg = doc[page]
    H = pg.rect.height
    Y = lambda y: H - y
    geom = DrawingGeometry(source=path, units="pt")

    for d in pg.get_drawings():
        dashes = (d.get("dashes") or "").strip()
        dashed = bool(dashes) and not dashes.startswith("[]")
        common = dict(linetype="DASHED" if dashed else "CONTINUOUS", lineweight=d.get("width"))
        pts, closed = [], d.get("closePath", False)
        bez: list = []

        def flush_bez():
            for k in range(0, len(bez), 4):
                chunk = bez[k:k + 4]
                if len(chunk) == 4 and _bezier_circle(geom, chunk, Y, common):
                    continue
                for it in chunk:                      # fall back to chords
                    _flush(geom, [(it[1].x, Y(it[1].y)), (it[4].x, Y(it[4].y))], False, common)
            bez.clear()

        for it in d["items"]:
            kind = it[0]
            if kind == "c":
                bez.append(it)
                continue
            if bez:
                flush_bez()
            if kind == "l":
                a, b = it[1], it[2]
                if pts and (abs(pts[-1][0] - a.x) > 1e-6 or abs(pts[-1][1] - Y(a.y)) > 1e-6):
                    _flush(geom, pts, False, common)
                    pts = []
                if not pts:
                    pts.append((a.x, Y(a.y)))
                pts.append((b.x, Y(b.y)))
            elif kind == "re":
                r = it[1]
                _flush(geom, [(r.x0, Y(r.y0)), (r.x1, Y(r.y0)), (r.x1, Y(r.y1)), (r.x0, Y(r.y1))], True, common)
            elif kind == "qu":
                q = it[1]
                _flush(geom, [(p.x, Y(p.y)) for p in (q.ul, q.ur, q.lr, q.ll)], True, common)
        if bez:
            flush_bez()
        if pts:
            _flush(geom, pts, closed and len(pts) > 2, common)

    # words -> text lines (merge words sharing block+line)
    lines: dict[tuple, list] = {}
    for x0, y0, x1, y1, word, blk, ln, _w in pg.get_text("words"):
        lines.setdefault((blk, ln), []).append((x0, y0, x1, y1, word))
    for words in lines.values():
        words.sort()
        x0, y0 = words[0][0], max(w[3] for w in words)
        h = max(w[3] for w in words) - min(w[1] for w in words)
        geom.texts.append(TextItem(" ".join(w[4] for w in words), (x0, Y(y0)), h))
    return geom


def _flush(geom, pts, closed, common) -> None:
    if len(pts) == 2 and not closed:
        geom.shapes.append(Shape("line", pts, **common))
    elif len(pts) >= 2:
        if closed and pts[0] == pts[-1]:
            pts = pts[:-1]
        geom.shapes.append(Shape("polygon" if closed else "polyline", pts, **common))


def _bezier_circle(geom, chunk, Y, common) -> bool:
    xs = [p.x for it in chunk for p in it[1:]]
    ys = [p.y for it in chunk for p in it[1:]]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if w and abs(w - h) / max(w, h) < 0.05:
        geom.shapes.append(Shape("circle", center=((max(xs) + min(xs)) / 2, Y((max(ys) + min(ys)) / 2)),
                                 radius=w / 2, **common))
        return True
    return False
