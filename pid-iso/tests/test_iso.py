import pytest

from pid_core import builders as b
from pid_core.geometry import DrawingGeometry
from pid_core.models import EquipmentType
from pid_core.symbols import SymbolType as S
from pid_core.symbols import extract_features
from pid_iso import (DIN19227Adapter, IEC81346Adapter, ISOParser, Iso14617Registry, Iso14617Symbol,
                     KKSAdapter, TagParseError, get_adapter, parse_iso14617, recognize_iso_symbol)

CASES = {
    S.CONTROL_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.line((-0.9, -0.9), (0.9, 0.9)),
                                                      b.triangle((0.9, 0.9), (0.5, 0.9), (0.9, 0.5))],
    S.GATE_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.line((0, -0.9), (0, 0.9))],
    S.CHECK_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.circle((0, 0), 0.2)],
    S.GLOBE_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.circle((0, 0), 0.5)],
    S.VALVE: lambda: b.bowtie(0, 0, 3, 2),
    S.PUMP: lambda: [b.circle((0, 0), 2), b.polyline([(-0.8, -0.8), (0.8, 0), (-0.8, 0.8)])],
    S.VERTICAL_DRUM: lambda: [b.rect(0, 0, 2, 4)],
}


@pytest.mark.parametrize("sym", list(CASES))
def test_iso_symbol_rules(sym):
    assert recognize_iso_symbol(extract_features(CASES[sym]())) == sym


def test_iec81346():
    r = IEC81346Adapter().parse("==A1=B2+C3-K1")
    assert r.parts == {"system": "A1", "function": "B2", "location": "C3", "device": "K1"}
    assert [n for n, _ in r.levels] == ["system", "function", "location", "device"]
    with pytest.raises(TagParseError):
        IEC81346Adapter().parse("FT-101")


def test_din19227():
    r = DIN19227Adapter().parse("FIC 101")
    assert (r.measured_variable, r.function_letters, r.loop_number) == ("F", "IC", "101")
    assert r.measured_variable_name == "Durchfluss"
    assert not DIN19227Adapter().matches("P-101")
    assert DIN19227Adapter(variables={"K": "Zeit"}).matches("KIC-1")


def test_kks():
    r = KKSAdapter().parse("1LAB10AA010")
    assert r.parts == {"f0": "1", "f1": "LAB10", "f2": "AA010"}
    r = KKSAdapter().parse("10 LBA20 AP001 BP001")
    assert r.parts["f3"] == "BP001"
    assert not KKSAdapter().matches("P-101")
    assert isinstance(get_adapter("kks"), KKSAdapter)


def test_iso14617_registry():
    g = DrawingGeometry(shapes=[b.circle((0, 0), 1), b.rect(10, 0, 12, 2), b.circle((30, 0), 1), b.line((29, 0), (31, 0))],
                        texts=[b.text("FIC", -0.4, 0.1, 0.5), b.text("101", -0.5, -0.6, 0.5), b.text("SUM", 10.2, 0.8, 0.5)])
    hits = parse_iso14617(g)
    assert sorted(h.part for h in hits) == [5, 6]
    dev = next(h for h in hits if h.part == 5)
    assert dev.raw_tag == "FIC 101" and dev.variable == "F" and dev.variable_name == "flow"
    reg = Iso14617Registry([])
    reg.register(Iso14617Symbol(6, "custom", lambda f: f.n_rects == 1))
    assert [h.name for h in parse_iso14617(g, registry=reg)] == ["custom"]
    assert [h.part for h in parse_iso14617(DrawingGeometry(shapes=[b.rect(0, 0, 2, 2)]))] == []   # unlabelled


def _drawing(tags=("P-101", "V-201")):
    shapes = [
        b.circle((10, 10), 2), b.polyline([(9.2, 9.2), (10.8, 10), (9.2, 10.8)]),   # pump with chevron
        b.line((12, 10), (28.5, 10)),
        *b.bowtie(30, 10, 3, 2), b.line((30, 9.2), (30, 10.8)),                       # gate valve
        b.line((31.5, 10), (40, 10)),
        b.rect(40, 6, 44, 14),                                                        # vertical drum
        b.circle((20, 20), 1),                                                        # 14617 device
        b.line((20, 19), (20, 14), linetype="DASHED"),                                # signal line
    ]
    texts = [b.text(tags[0], 9, 5), b.text(tags[1], 41, 3),
             b.text("FIC", 19.6, 20.1, 0.5), b.text("101", 19.4, 19.4, 0.5)]
    return DrawingGeometry(shapes=shapes, texts=texts)


def test_iso_parser_end_to_end():
    parser = ISOParser(pipe_min_length=5)
    doc = parser.parse_geometry(_drawing())
    eq = {e.tag: e for e in doc.equipment}
    assert set(eq) == {"P-101", "V-201"}
    assert eq["P-101"].type == EquipmentType.PUMP and eq["V-201"].symbol == "vertical_drum"
    assert [c.symbol for c in doc.components] == ["gate_valve"]
    assert [i.tag for i in doc.instruments] == ["FIC 101"]
    assert len(doc.lines) == 2 and len(doc.signals) == 1
    assert parser.graph.paths("P-101", "V-201") == [["P-101", "gate_valve-001", "V-201"]]
    assert doc.metadata["tag_scheme"] == "DIN 19227"


def test_iso_parser_auto_pipe_length_and_kks():
    parser = ISOParser(tag_adapter=KKSAdapter())
    doc = parser.parse_geometry(_drawing(("1LAB10AP001", "1LAB10BB001")))
    assert {e.tag for e in doc.equipment} == {"1LAB10AP001", "1LAB10BB001"}
    assert len(doc.lines) == 2
