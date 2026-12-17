"""PIP PIC001 adopts ISA-5.1 for instruments. This wrapper runs pid-isa and layers on
PIP drafting conventions: line-weight classes, off-page connectors, legend sheet data."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping, Optional

from pid_core.geometry import DrawingGeometry, Shape, TextItem
from pid_core.models import Instrument, PIDDocument, Point, SignalType
from pid_isa import ISAParser
from pid_isa.isa_bubble_decoder import Bubble
from pid_isa.isa_line_decoder import ClassifiedLine


class LineWeightClass(str, Enum):
    MAJOR = "major"        # process piping
    MINOR = "minor"        # secondary piping / equipment outline
    SIGNAL = "signal"      # instrument signals


@dataclass
class LineWeightThresholds:
    major_min: float = 0.5     # mm
    minor_min: float = 0.25


def classify_line_weight(weight: Optional[float], th: LineWeightThresholds = LineWeightThresholds()
                         ) -> Optional[LineWeightClass]:
    if weight is None:
        return None
    if weight >= th.major_min:
        return LineWeightClass.MAJOR
    if weight >= th.minor_min:
        return LineWeightClass.MINOR
    return LineWeightClass.SIGNAL


@dataclass
class OffPageConnector:
    direction: str            # "from" | "to"
    reference: str
    position: Point


_OPC_RE = re.compile(r"^\s*(FROM|TO)\b[\s:]*(.+)$", re.IGNORECASE)


def detect_off_page_connectors(texts: list[TextItem]) -> list[OffPageConnector]:
    out = []
    for t in texts:
        m = _OPC_RE.match(t.text)
        if m and len(m.group(2)) >= 3:
            out.append(OffPageConnector(m.group(1).lower(), m.group(2).strip(), t.position))
    return out


_LEGEND_HEADINGS = ("LEGEND", "SYMBOLS", "ABBREVIATIONS", "GENERAL NOTES", "NOTES")
_ABBREV_RE = re.compile(r"^\s*([A-Z0-9/&]{1,8})\s*[-–=:]\s*(.{3,})$")


@dataclass
class PIPLegend:
    is_legend_sheet: bool = False
    headings: dict[str, Point] = field(default_factory=dict)
    abbreviations: dict[str, str] = field(default_factory=dict)


def detect_legend(geom: DrawingGeometry) -> PIPLegend:
    leg = PIPLegend()
    for t in geom.texts:
        up = t.text.strip().upper()
        if up in _LEGEND_HEADINGS:
            leg.headings[up] = t.position
    leg.is_legend_sheet = "LEGEND" in leg.headings or ("SYMBOLS" in leg.headings and "ABBREVIATIONS" in leg.headings)
    if "ABBREVIATIONS" in leg.headings:
        hy = leg.headings["ABBREVIATIONS"][1]
        for t in geom.texts:
            m = _ABBREV_RE.match(t.text)
            if m and t.position[1] < hy and (" " in m.group(2) or any(c.islower() for c in m.group(2))):
                leg.abbreviations[m.group(1)] = m.group(2).strip()
    return leg


@dataclass
class PIPISAResult:
    instruments: list[Instrument]
    lines: list[ClassifiedLine]
    bubbles: list[Bubble]
    consumed: set


class PIPISAWrapper:
    def __init__(self, thresholds: Optional[LineWeightThresholds] = None,
                 first_letter_overrides: Optional[Mapping[str, str]] = None,
                 function_overrides: Optional[Mapping[str, str]] = None) -> None:
        self.thresholds = thresholds or LineWeightThresholds()
        self.isa = ISAParser(first_letter_overrides=first_letter_overrides,
                             function_overrides=function_overrides)

    def analyse(self, geometry: DrawingGeometry, document: PIDDocument) -> PIPISAResult:
        isa = self.isa
        isa.geometry, isa.document = geometry, document
        isa._bubbles = isa._classified = isa._instruments = None
        isa._valid_bubbles = []
        instruments = isa.extract_instruments()
        bubbles = isa.instrument_bubbles()
        lines = isa.classified_lines()
        consumed: set[int] = set()
        for b in bubbles:
            consumed |= b.consumed
        # PIP drafting rule: process piping is drawn heavier than instrument signals
        for c in lines:
            wc = classify_line_weight(c.shape.lineweight, self.thresholds)
            if c.signal_type == SignalType.PROCESS and wc == LineWeightClass.SIGNAL and c.shape.length > 0:
                document.warnings.append(
                    f"thin ({c.shape.lineweight} mm) process line at {c.shape.points[0]} -- check line weight")
        return PIPISAResult(instruments, lines, bubbles, consumed)
