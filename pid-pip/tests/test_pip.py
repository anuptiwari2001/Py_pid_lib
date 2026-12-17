import pytest

from pid_core import builders as b
from pid_core.geometry import DrawingGeometry
from pid_core.models import EquipmentType, InstrumentLocation, SignalType
from pid_core.symbols import SymbolType as S
from pid_core.symbols import extract_features
from pid_pip import (LineWeightClass, PIPParser, classify_line_weight, detect_legend,
                     detect_off_page_connectors, is_pip_line_tag, parse_pip_line_tag,
                     recognize_pip_symbol)


# ------------------------------------------------------------ line numbers
def test_line_tag_examples_from_spec():
    t = parse_pip_line_tag('3"-P-1011-CS150-H')
    assert (t.nps, t.service, t.sequence, t.spec_class, t.insulation_tracing) == ('3"', "P", "1011", "CS150", "H")
    assert t.service_description == "Process"
    t = parse_pip_line_tag('4"-HC-2041-A1A-ET')
    assert (t.nps, t.service, t.sequence, t.spec_class, t.insulation_tracing) == ('4"', "HC", "2041", "A1A", "ET")
    assert t.insulation_description == "Electric traced"
    assert t.service_description == "Hydrocarbon"


def test_line_tag_variants():
    assert parse_pip_line_tag('1-1/2"-CW-0012-CS150').insulation_tracing is None
    assert parse_pip_line_tag('1-1/2"-CW-0012-CS150').nps == '1-1/2"'
    assert parse_pip_line_tag('3"-P-1011-CS150-H').to_line().line_id == '3"-P-1011-CS150-H'
    assert not is_pip_line_tag("FT-101")
    assert not is_pip_line_tag("hello")


# ------------------------------------------------------------ symbols
def feat(shapes):
    return extract_features(shapes)


CASES = {
    S.GATE_VALVE: lambda: b.bowtie(0, 0, 3, 2),
    S.GLOBE_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.circle((0, 0), 0.5)],
    S.CONTROL_VALVE: lambda: b.bowtie(0, 0, 3, 2) + [b.line((0, 0), (0, 2)), b.arc((0, 2), 0.8, 0, 180)],
    S.PSV: lambda: b.bowtie(0, 0, 3, 2) + [b.zigzag(-1.2, 2.5, 1.2, 0.3, 6)],
    S.CHECK_VALVE: lambda: [b.triangle((-1, -1), (-1, 1), (1, 0)), b.line((1, -1), (1, 1))],
    S.CENTRIFUGAL_PUMP: lambda: [b.circle((0, 0), 2), b.line((0, 2), (3, 2))],
    S.RECIPROCATING_PUMP: lambda: [b.circle((0, 0), 2), b.rect(-0.8, -0.5, 0.8, 0.5)],
    S.CENTRIFUGAL_COMPRESSOR: lambda: [b.circle((0, 0), 2), b.line((-1.4, 1.4), (1.2, -0.2)),
                                       b.line((-1.4, -1.4), (1.2, 0.2))],
    S.VERTICAL_DRUM: lambda: [b.rect(0, 0, 2, 4)],
    S.HORIZONTAL_DRUM: lambda: [b.rect(0, 0, 4, 2)],
    S.COLUMN: lambda: [b.rect(0, 0, 2, 8)],
    S.TRAYED_COLUMN: lambda: [b.rect(0, 0, 2, 8)] + [b.line((0, y), (2, y)) for y in (1.5, 3, 4.5, 6)],
    S.PACKED_COLUMN: lambda: [b.rect(0, 0, 2, 8), b.line((0, 1), (2, 3)), b.line((0, 3), (2, 5)),
                              b.line((0, 5), (2, 7))],
    S.CONE_ROOF_TANK: lambda: [b.rect(0, 0, 6, 4), b.triangle((0, 4), (6, 4), (3, 6))],
    S.SHELL_TUBE_EXCHANGER: lambda: [b.rect(0, 0, 5, 2), b.zigzag(0.5, 1, 4.5, 0.5, 6)],
    S.KETTLE_REBOILER: lambda: [b.circle((0, 0), 1), b.circle((1.2, 0), 1.6), b.zigzag(-0.5, 0, 0.5, 0.3, 6)],
    S.AIR_COOLER: lambda: [b.rect(0, 0, 5, 2), b.line((0, 0), (2, 2)), b.line((1.5, 0), (3.5, 2)),
                           b.line((3, 0), (5, 2))],
}


@pytest.mark.parametrize("sym", list(CASES))
def test_symbol_rules(sym):
    assert recognize_pip_symbol(feat(CASES[sym]())) == sym


def test_unknown_symbol():
    assert recognize_pip_symbol(feat([b.line((0, 0), (1, 1))])) == S.UNKNOWN


# ------------------------------------------------------- PIP wrapper pieces
def test_line_weight_classes():
    assert classify_line_weight(0.7) == LineWeightClass.MAJOR
    assert classify_line_weight(0.3) == LineWeightClass.MINOR
    assert classify_line_weight(0.1) == LineWeightClass.SIGNAL
    assert classify_line_weight(None) is None


def test_off_page_and_legend():
    texts = [b.text("TO P&ID 1234-002", 0, 0), b.text("FROM P-4001 TIE-IN", 0, 5), b.text("TOTAL", 0, 9),
             b.text("LEGEND", 0, 20), b.text("ABBREVIATIONS", 0, 18), b.text("FC - Fail closed", 0, 16),
             b.text("10-PDT-3001", 0, 14)]
    ops = detect_off_page_connectors(texts)
    assert [(o.direction, o.reference) for o in ops] == [("to", "P&ID 1234-002"), ("from", "P-4001 TIE-IN")]
    leg = detect_legend(DrawingGeometry(texts=texts))
    assert leg.is_legend_sheet and leg.abbreviations == {"FC": "Fail closed"}


# ----------------------------------------------------------------- end to end
def _drawing():
    shapes = [
        # P-101 pump: circle + tangential outlet
        b.circle((10, 10), 2), b.line((10, 12), (13, 12)),
        # piping
        b.line((13, 12), (28.5, 12), weight=0.6),
        *b.bowtie(30, 12, 3, 2),                       # gate valve
        b.line((31.5, 12), (40, 12), weight=0.6),
        # V-201 vertical drum
        b.rect(40, 8, 44, 16),
        # FT-101 field bubble + signal to nothing
        b.circle((20, 20), 1),
    ]
    texts = [
        b.text("P-101", 9, 5), b.text("V-201", 41, 4),
        b.text('3"-P-1011-CS150-H', 14, 13), b.text('4"-HC-2041-A1A-ET', 30.5, 13),
        b.text("FT", 19.6, 20.1, 0.5), b.text("101", 19.4, 19.4, 0.5),
        b.text("TO P&ID 1234-002", 0, 30), b.text("NOTES", 0, 40),
    ]
    return DrawingGeometry(shapes=shapes, texts=texts, source="synthetic")


def test_pip_parser_end_to_end():
    parser = PIPParser()
    doc = parser.parse_geometry(_drawing())

    eq = {e.tag: e for e in doc.equipment}
    assert set(eq) == {"P-101", "V-201"}
    assert eq["P-101"].type == EquipmentType.PUMP and eq["P-101"].symbol == "centrifugal_pump"
    assert eq["V-201"].type == EquipmentType.VESSEL and eq["V-201"].symbol == "vertical_drum"

    lines = {l.line_id: l for l in doc.lines}
    assert set(lines) == {'3"-P-1011-CS150-H', '4"-HC-2041-A1A-ET'}
    assert lines['3"-P-1011-CS150-H'].service == "P" and lines['4"-HC-2041-A1A-ET'].spec_class == "A1A"
    assert [c.symbol for c in doc.components] == ["gate_valve"]
    assert all(l.inline_components == ["gate_valve-001"] for l in lines.values())

    assert [i.tag for i in doc.instruments] == ["FT-101"]
    assert doc.instruments[0].location == InstrumentLocation.FIELD
    assert doc.metadata["off_page_connectors"][0]["reference"] == "P&ID 1234-002"

    # topology: pump -> valve -> vessel
    assert parser.graph.downstream("P-101") == {"gate_valve-001", "V-201"}
    assert parser.graph.paths("P-101", "V-201") == [["P-101", "gate_valve-001", "V-201"]]
    assert '"centrifugal_pump"' in parser.export_json()
