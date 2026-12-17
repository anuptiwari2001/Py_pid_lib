"""PIP PIC001 drawing parser."""
from __future__ import annotations

import re
import statistics
from typing import Mapping, Optional

from pid_core.base_parser import BasePIDParser
from pid_core.geometry import dist, point_polyline_distance
from pid_core.models import (BBox, Equipment, EquipmentType, InlineComponent, Instrument,
                             PipingLine, SignalLine, SignalType)
from pid_core.symbols import (SYMBOL_EQUIPMENT_TYPE, TAG_PREFIX_EQUIPMENT_TYPE, VALVE_SYMBOLS,
                              SymbolType)

from .pip_isa_wrapper import (LineWeightThresholds, PIPISAWrapper, detect_legend,
                              detect_off_page_connectors)
from .pip_line_parser import PIPLineTagError, parse_pip_line_tag
from .pip_symbol_recognizer import recognize_clusters

_EQUIP_TAG = re.compile(r"^[A-Z]{1,3}-?\d{2,5}[A-Z]{0,2}$")


class PIPParser(BasePIDParser):
    standard = "PIP PIC001"

    def __init__(self, tolerance: Optional[float] = None, pipe_min_length: Optional[float] = None,
                 thresholds: Optional[LineWeightThresholds] = None,
                 service_codes: Optional[Mapping[str, str]] = None,
                 insulation_codes: Optional[Mapping[str, str]] = None,
                 first_letter_overrides: Optional[Mapping[str, str]] = None,
                 function_overrides: Optional[Mapping[str, str]] = None) -> None:
        super().__init__(tolerance)
        self.pipe_min_length = pipe_min_length
        self.service_codes, self.insulation_codes = service_codes, insulation_codes
        self.wrapper = PIPISAWrapper(thresholds, first_letter_overrides, function_overrides)
        self._res: Optional[dict] = None

    def parse_geometry(self, geometry):
        self._res = None
        return super().parse_geometry(geometry)

    # ----------------------------------------------------------------------
    def _analyse(self) -> dict:
        if self._res is not None:
            return self._res
        g, doc = self.geometry, self.document
        tol = self.tolerance or g.default_tolerance()
        isa = self.wrapper.analyse(g, doc)
        in_bubble = lambda t: any(b.bbox.contains(t.center) for b in isa.bubbles)
        texts = [t for t in g.texts if not in_bubble(t)]

        # --- split long pipes from symbol internals --------------------------
        closed = [s for s in g.shapes if s.kind in ("circle", "polygon", "arc") and id(s) not in isa.consumed]
        sizes = [max(s.bbox.width, s.bbox.height) for s in closed]
        pipe_min = self.pipe_min_length or (2.5 * statistics.median(sizes) if sizes else 0.0)
        pipes = [c for c in isa.lines if c.signal_type == SignalType.PROCESS and c.shape.length >= pipe_min]
        used = set(isa.consumed)
        signals = []
        for c in isa.lines:
            if c.signal_type == SignalType.PROCESS:
                continue
            ends = (c.shape.points[0], c.shape.points[-1])
            if c.shape.length >= pipe_min or any(b.bbox.contains(p, tol) for b in isa.bubbles for p in ends):
                signals.append(c)
                used |= {id(c.shape)} | c.markers
        for c in pipes:
            used.add(id(c.shape))

        # --- pipelines + PIP line numbers -----------------------------------------
        lines: list[PipingLine] = []
        for c in pipes:
            lines.append(PipingLine(line_id="", path=list(c.shape.points)))
        tagged: set[int] = set()
        for t in texts:
            try:
                tag = parse_pip_line_tag(t.text, self.service_codes, self.insulation_codes)
            except PIPLineTagError:
                continue
            reach = max(3 * t.height, 5 * tol)
            cands = [(point_polyline_distance(t.center, ln.path), i) for i, ln in enumerate(lines)
                     if i not in tagged]
            cands = [x for x in cands if x[0] <= reach]
            if not cands:
                doc.warnings.append(f"line number {t.text!r} has no pipe nearby")
                continue
            _, i = min(cands)
            ln = lines[i]
            tagged.add(i)
            new = tag.to_line(ln.path)
            lines[i] = new
        n = 0
        for i, ln in enumerate(lines):
            if not ln.line_id:
                n += 1
                ln.line_id = f"UNTAGGED-{n:03d}"

        # --- symbols -> equipment & inline components --------------------------------
        sym_shapes = [s for s in g.shapes if id(s) not in used]
        equipment: list[Equipment] = []
        components: list[InlineComponent] = []
        eq_texts = [t for t in texts if _EQUIP_TAG.match(t.text.strip().upper())]
        taken: set[int] = set()
        counters: dict[str, int] = {}
        if sym_shapes:
            for rec in recognize_clusters(sym_shapes, gap=tol):
                size = max(rec.bbox.width, rec.bbox.height)
                if rec.symbol in VALVE_SYMBOLS:
                    k = counters[rec.symbol.value] = counters.get(rec.symbol.value, 0) + 1
                    components.append(InlineComponent(f"{rec.symbol.value}-{k:03d}", rec.symbol.value,
                                                      rec.bbox, rec.bbox.center))
                    continue
                best, bd = None, 1.5 * size
                for t in eq_texts:
                    if id(t) in taken:
                        continue
                    d = 0.0 if rec.bbox.contains(t.center) else min(
                        dist(t.center, p) for p in [(rec.bbox.x_min, rec.bbox.y_min), (rec.bbox.x_min, rec.bbox.y_max),
                                                   (rec.bbox.x_max, rec.bbox.y_min), (rec.bbox.x_max, rec.bbox.y_max),
                                                   (rec.bbox.center[0], rec.bbox.y_min), (rec.bbox.center[0], rec.bbox.y_max),
                                                   (rec.bbox.x_min, rec.bbox.center[1]), (rec.bbox.x_max, rec.bbox.center[1])])
                    if d <= bd:
                        best, bd = t, d
                if best is not None:
                    taken.add(id(best))
                    tag = best.text.strip().upper()
                    etype = SYMBOL_EQUIPMENT_TYPE.get(rec.symbol) or TAG_PREFIX_EQUIPMENT_TYPE.get(tag[0], EquipmentType.OTHER)
                    equipment.append(Equipment(tag, etype, rec.symbol.value, rec.bbox))
                elif rec.symbol != SymbolType.UNKNOWN:
                    k = counters["eq"] = counters.get("eq", 0) + 1
                    tag = f"UNTAGGED-{k:03d}"
                    doc.warnings.append(f"{rec.symbol.value} at {rec.bbox.center} has no equipment tag")
                    equipment.append(Equipment(tag, SYMBOL_EQUIPMENT_TYPE[rec.symbol], rec.symbol.value, rec.bbox))

        # pipes passing through / ending at an inline component list it
        for comp in components:
            for ln in lines:
                touches = (comp.bbox.contains(ln.path[0], tol) or comp.bbox.contains(ln.path[-1], tol)
                           or point_polyline_distance(comp.position, ln.path) <= tol)
                if touches:
                    ln.inline_components.append(comp.component_id)

        doc.metadata["off_page_connectors"] = [vars(o) for o in detect_off_page_connectors(texts)]
        leg = detect_legend(g)
        doc.metadata["legend"] = {"is_legend_sheet": leg.is_legend_sheet,
                                  "headings": leg.headings, "abbreviations": leg.abbreviations}
        self._res = dict(instruments=isa.instruments, lines=lines, components=components,
                         equipment=equipment,
                         signals=[SignalLine(c.signal_type, list(c.shape.points), line_id=f"S{i + 1:03d}")
                                  for i, c in enumerate(signals)])
        return self._res

    # ---- BasePIDParser API --------------------------------------------------------
    def extract_instruments(self) -> list[Instrument]:
        return self._analyse()["instruments"]

    def extract_lines(self) -> list[PipingLine]:
        return self._analyse()["lines"]

    def extract_equipment(self) -> list[Equipment]:
        return self._analyse()["equipment"]

    def extract_components(self) -> list[InlineComponent]:
        return self._analyse()["components"]

    def extract_signals(self) -> list[SignalLine]:
        return self._analyse()["signals"]
