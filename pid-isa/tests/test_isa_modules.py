import math

import ezdxf
import pytest

from pid_core import builders as b
from pid_core.geometry import DrawingGeometry
from pid_core.models import FailSafe, InstrumentLocation, SignalType
from pid_isa import (ISAParser, attach_failsafe, classify_all_lines, decode_bubble_descriptor,
                     decode_signal_line, detect_bubbles, parse_failsafe)


# ---------------------------------------------------------------- bubbles
def test_bubble_descriptor_table():
    D = decode_bubble_descriptor
    assert D("circle")[0] == InstrumentLocation.FIELD
    assert D("circle", line="solid")[0] == InstrumentLocation.PANEL
    assert D("circle", line="dashed")[0] == InstrumentLocation.BEHIND_PANEL
    assert D("circle", inner="diamond")[0] == InstrumentLocation.DCS
    assert D("circle", inner="hexagon")[0] == InstrumentLocation.DCS
    assert D("hexagon")[0] == InstrumentLocation.COMPUTER
    assert D("square", inner="diamond")[0] == InstrumentLocation.PLC


def _geom(shapes, texts=()):
    return DrawingGeometry(shapes=list(shapes), texts=list(texts))


def test_detect_bubbles_all_kinds():
    shapes = [
        b.circle((0, 0), 1),                                                       # field
        b.circle((10, 0), 1), b.line((9, 0), (11, 0)),                             # panel
        b.circle((20, 0), 1), b.line((19, 0), (21, 0), linetype="DASHED"),         # behind panel
        b.circle((30, 0), 1), b.diamond(30, 0, 0.5),                               # DCS (diamond)
        b.circle((40, 0), 1), b.hexagon(40, 0, 0.5),                               # DCS (hexagon)
        b.hexagon(50, 0, 1),                                                       # computer
        b.rect(58, -1, 62, 1), b.diamond(60, 0, 0.8),                              # PLC
    ]
    locs = [x.location for x in detect_bubbles(_geom(shapes))]
    assert locs.count(InstrumentLocation.FIELD) == 1
    assert locs.count(InstrumentLocation.PANEL) == 1
    assert locs.count(InstrumentLocation.BEHIND_PANEL) == 1
    assert locs.count(InstrumentLocation.DCS) == 2
    assert locs.count(InstrumentLocation.COMPUTER) == 1
    assert locs.count(InstrumentLocation.PLC) == 1


# ------------------------------------------------------------------ lines
def test_decode_signal_line_table():
    D = decode_signal_line
    assert D("solid") == SignalType.PROCESS
    assert D("solid", slashes=2) == SignalType.PNEUMATIC
    assert D("dashed") == SignalType.ELECTRICAL
    assert D("solid", slashes=1) == SignalType.HYDRAULIC
    assert D("solid", x_markers=1) == SignalType.CAPILLARY
    assert D("solid", bubble_markers=1) == SignalType.DATA_LINK
    assert D("solid", wavy=True) == SignalType.ELECTROMAGNETIC


def _marks(x_positions, y, angle_pairs, length=0.6):
    out = []
    for x in x_positions:
        for ang in angle_pairs:
            dx, dy = math.cos(math.radians(ang)) * length / 2, math.sin(math.radians(ang)) * length / 2
            out.append(b.line((x - dx, y - dy), (x + dx, y + dy)))
    return out


def test_classify_lines_geometry():
    main = lambda y, **k: b.line((0, y), (20, y), **k)
    shapes = (
        [main(0)]                                                                   # process
        + [main(10)] + [b.line((9.8, 9.8), (10.2, 10.2)), b.line((10.3, 9.8), (10.7, 10.2))]  # //
        + [main(20)] + [b.line((9.8, 19.8), (10.2, 20.2))]                          # /
        + [main(30)] + _marks([10], 30, [45, 135])                                  # X
        + [main(40), b.circle((10, 40), 0.4), b.circle((15, 40), 0.4)]              # data link
        + [main(50, linetype="DASHED")]                                             # electrical
        + [b.polyline([(0, 60), (2, 61), (4, 59), (6, 61), (8, 59), (10, 61), (12, 59), (14, 61)])]  # wavy
    )
    got = {round(c.shape.points[0][1]) if c.shape.kind == "line" else 60: c.signal_type
           for c in classify_all_lines(shapes) if c.shape.length >= 10}
    assert got[0] == SignalType.PROCESS
    assert got[10] == SignalType.PNEUMATIC
    assert got[20] == SignalType.HYDRAULIC
    assert got[30] == SignalType.CAPILLARY
    assert got[40] == SignalType.DATA_LINK
    assert got[50] == SignalType.ELECTRICAL
    assert got[60] == SignalType.ELECTROMAGNETIC


# --------------------------------------------------------------- fail-safe
@pytest.mark.parametrize("txt,exp", [("FC", FailSafe.FC), ("(FO)", FailSafe.FO), ("F.L.", FailSafe.FL),
                                     ("fi", FailSafe.FI), ("Fail Closed", FailSafe.FC), ("FOX", None)])
def test_failsafe_parse(txt, exp):
    assert parse_failsafe(txt) == exp


# ---------------------------------------------------------- end to end DXF
def _build_dxf(path):
    doc = ezdxf.new(setup=True)
    m = doc.modelspace()

    def bubble(cx, cy, top, bottom, bar=False):
        m.add_circle((cx, cy), 1)
        if bar:
            m.add_line((cx - 1, cy), (cx + 1, cy))
        m.add_text(top, dxfattribs={"insert": (cx - 0.4, cy + 0.1), "height": 0.5})
        m.add_text(bottom, dxfattribs={"insert": (cx - 0.6, cy - 0.6), "height": 0.5})

    bubble(10, 10, "FT", "101A")
    bubble(20, 10, "FIC", "101", bar=True)
    bubble(20, 2, "FCV", "101")
    m.add_line((11, 10), (19, 10), dxfattribs={"linetype": "DASHED"})       # electrical FT -> FIC
    m.add_line((20, 9), (20, 3))                                            # pneumatic FIC -> FCV
    m.add_line((19.8, 5.8), (20.2, 6.2))
    m.add_line((19.8, 5.4), (20.2, 5.8))
    m.add_line((0, 0), (30, 0))                                             # process line
    m.add_text("FC", dxfattribs={"insert": (21.5, 2), "height": 0.5})
    doc.saveas(path)


def test_isa_parser_end_to_end(tmp_path):
    p = tmp_path / "loop.dxf"
    _build_dxf(p)
    parser = ISAParser()
    doc = parser.parse_file(str(p))

    tags = {i.tag: i for i in doc.instruments}
    assert set(tags) == {"FT-101A", "FIC-101", "FCV-101"}
    assert tags["FT-101A"].location == InstrumentLocation.FIELD and tags["FT-101A"].suffix == "A"
    assert tags["FIC-101"].location == InstrumentLocation.PANEL
    assert tags["FCV-101"].fail_safe == FailSafe.FC

    types = sorted(s.signal_type.value for s in doc.signals)
    assert types == ["electrical", "pneumatic"]
    assert len(doc.lines) == 1

    assert len(doc.loops) == 1 and doc.loops[0].loop_id == "F-101"
    assert [i.tag for i in doc.loops[0].final_elements] == ["FCV-101"]

    edges = {(u, v, d["signal_type"]) for u, v, d in parser.graph.g.edges(data=True) if d["kind"] == "signal"}
    assert ("FT-101A", "FIC-101", "electrical") in edges
    assert ("FIC-101", "FCV-101", "pneumatic") in edges
    assert "FIC-101" in parser.graph.downstream("FT-101A")
    assert '"FT-101A"' in parser.export_json()
