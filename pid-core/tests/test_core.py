import json

import ezdxf
import pymupdf as fitz

from pid_core import (BasePIDParser, Equipment, EquipmentType, Instrument, NodeKind, PIDGraph,
                      PipingLine, build_control_loops, cluster_shapes, extract_features,
                      load_geometry)
from pid_core import builders as b
from pid_core.geometry import is_zigzag


def test_shape_classes():
    assert b.triangle((0, 0), (1, 0), (0, 1)).shape_class == "triangle"
    assert b.rect(0, 0, 2, 1).shape_class == "rect"
    assert b.diamond(0, 0, 1).shape_class == "diamond"
    assert b.hexagon(0, 0, 1).shape_class == "hexagon"
    assert b.circle((0, 0), 1).shape_class == "circle"


def test_zigzag():
    assert is_zigzag(b.zigzag(0, 0, 5, 0.5).points)
    assert not is_zigzag([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)])


def test_cluster_and_bowtie_features():
    shapes = b.bowtie(0, 0, 2, 1) + [b.circle((10, 10), 1)]
    clusters = cluster_shapes(shapes)
    assert len(clusters) == 2
    f = extract_features(next(c for c in clusters if len(c) == 2))
    assert f.has_bowtie and f.n_triangles == 0


def test_graph_basic():
    g = PIDGraph()
    g.add_equipment(Equipment("P-101", EquipmentType.PUMP))
    g.add_equipment(Equipment("V-201", EquipmentType.VESSEL))
    g.add_line(PipingLine("L1", start_node="P-101", end_node="V-201"))
    assert g.downstream("P-101") == {"V-201"}
    assert g.upstream("V-201") == {"P-101"}
    assert set(g.nodes_of_kind(NodeKind.EQUIPMENT)) == {"P-101", "V-201"}


def test_control_loops():
    ins = [Instrument("FE-101", "F", function="E", loop_number="101"),
           Instrument("FT-101", "F", function="T", loop_number="101"),
           Instrument("FIC-101", "F", function="IC", loop_number="101"),
           Instrument("FCV-101", "F", function="CV", loop_number="101"),
           Instrument("PT-9", "P", function="T", loop_number="9")]
    loops = build_control_loops(ins)
    assert len(loops) == 1
    L = loops[0]
    assert L.loop_id == "F-101"
    assert [i.tag for i in L.primary_elements] == ["FE-101"]
    assert [i.tag for i in L.transmitters] == ["FT-101"]
    assert [i.tag for i in L.controllers] == ["FIC-101"]
    assert [i.tag for i in L.final_elements] == ["FCV-101"]


def test_dxf_adapter(tmp_path):
    doc = ezdxf.new(setup=True)
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"linetype": "DASHED"})
    msp.add_circle((5, 5), 1)
    msp.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)
    msp.add_text("FT", dxfattribs={"insert": (4, 5), "height": 0.5})
    msp.add_arc((0, 0), 2, 0, 180)
    p = tmp_path / "t.dxf"
    doc.saveas(p)
    g = load_geometry(str(p))
    kinds = sorted(s.kind for s in g.shapes)
    assert kinds == ["arc", "circle", "line", "polygon"]
    assert next(s for s in g.shapes if s.kind == "line").is_dashed
    assert g.texts[0].text == "FT"


def test_svg_adapter(tmp_path):
    p = tmp_path / "t.svg"
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg">'
                 '<circle cx="5" cy="5" r="2"/><line x1="0" y1="0" x2="10" y2="0" stroke-dasharray="4 2"/>'
                 '<rect x="0" y="0" width="4" height="2"/><text x="1" y="1" font-size="2">PIC-1</text>'
                 '<path d="M0,0 L5,5 L10,0"/></svg>')
    g = load_geometry(str(p))
    assert {s.kind for s in g.shapes} >= {"circle", "line", "polygon", "polyline"}
    assert any(s.kind == "line" and s.is_dashed for s in g.shapes)
    assert g.texts[0].text == "PIC-1"
    assert next(s for s in g.shapes if s.kind == "circle").center == (5, -5)   # y flipped


def test_pdf_adapter(tmp_path):
    p = tmp_path / "t.pdf"
    d = fitz.open()
    page = d.new_page(width=300, height=300)
    page.draw_circle((100, 100), 20, width=1)
    page.draw_line((10, 10), (200, 10), width=1)
    page.insert_text((50, 250), "FT-101", fontsize=10)
    d.save(p)
    g = load_geometry(str(p))
    assert any(s.kind == "circle" and abs(s.radius - 20) < 1 for s in g.shapes)
    assert any(s.kind == "line" for s in g.shapes)
    assert any("FT-101" in t.text for t in g.texts)


def test_xml_adapter(tmp_path):
    p = tmp_path / "t.xml"
    p.write_text('<Drawing units="mm"><Line x1="0" y1="0" x2="5" y2="0" linetype="DASHED"/>'
                 '<Circle cx="1" cy="1" r="1"/><Text x="0" y="0" height="2">TT-5</Text></Drawing>')
    g = load_geometry(str(p))
    assert len(g.shapes) == 2 and g.texts[0].text == "TT-5"


class _Dummy(BasePIDParser):
    def extract_instruments(self):
        return [Instrument("FT-1", "F", function="T", loop_number="1")]

    def extract_lines(self):
        return [PipingLine("L1", path=[(0, 0), (10, 0)])]


def test_base_parser_pipeline(tmp_path):
    p = tmp_path / "t.xml"
    p.write_text('<Drawing><Line x1="0" y1="0" x2="1" y2="1"/></Drawing>')
    parser = _Dummy()
    doc = parser.parse_file(str(p))
    assert doc.instruments[0].tag == "FT-1"
    data = json.loads(parser.export_json())
    assert data["lines"][0]["start_node"] == "J001" and "graph" in data
