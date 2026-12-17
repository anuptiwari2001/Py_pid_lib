"""ISO 10628 / ISO 14617 drawing parser with a pluggable tag grammar."""
from __future__ import annotations

import re
from typing import Optional

from pid_core.base_parser import BasePIDParser
from pid_core.geometry import dist
from pid_core.models import (Equipment, EquipmentType, InlineComponent, Instrument, PipingLine,
                             SignalLine, SignalType)
from pid_core.symbols import (SYMBOL_EQUIPMENT_TYPE, TAG_PREFIX_EQUIPMENT_TYPE, VALVE_SYMBOLS,
                              SymbolType, cluster_shapes, estimate_pipe_min_length)

from .iso_10628_parser import recognize_clusters
from .iso_14617_parser import Iso14617Registry, parse_iso14617
from .iso_tag_adapter import DIN19227Adapter, TagAdapter, TagParseError

_FALLBACK_EQUIP_TAG = re.compile(r"^[A-Z]{1,3}-?\d{2,5}[A-Z]{0,2}$")


def _dist_to_bbox(p, b) -> float:
    dx = max(b.x_min - p[0], 0, p[0] - b.x_max)
    dy = max(b.y_min - p[1], 0, p[1] - b.y_max)
    return (dx * dx + dy * dy) ** 0.5


class ISOParser(BasePIDParser):
    standard = "ISO 10628 / ISO 14617"

    def __init__(self, tag_adapter: Optional[TagAdapter] = None, tolerance: Optional[float] = None,
                 pipe_min_length: Optional[float] = None,
                 registry: Optional[Iso14617Registry] = None) -> None:
        super().__init__(tolerance)
        self.tag_adapter = tag_adapter or DIN19227Adapter()
        self.pipe_min_length = pipe_min_length
        self.registry = registry or Iso14617Registry()
        self._res: Optional[dict] = None

    def parse_geometry(self, geometry):
        self._res = None
        return super().parse_geometry(geometry)

    def _analyse(self) -> dict:
        if self._res is not None:
            return self._res
        g, doc = self.geometry, self.document
        tol = self.tolerance or g.default_tolerance()
        pipe_min = self.pipe_min_length or estimate_pipe_min_length(g.shapes)

        lines, signals, used = [], [], set()
        for s in g.shapes:
            if s.kind in ("line", "polyline") and s.length >= pipe_min:
                used.add(id(s))
                if s.is_dashed:
                    signals.append(SignalLine(SignalType.UNKNOWN, list(s.points), line_id=f"S{len(signals) + 1:03d}"))
                else:
                    lines.append(PipingLine(line_id=f"L{len(lines) + 1:03d}", path=list(s.points)))

        sym_shapes = [s for s in g.shapes if id(s) not in used]
        instruments: list[Instrument] = []
        in_hit: set[int] = set()
        hits = parse_iso14617(g, sym_shapes, self.registry, gap=tol)
        for h in hits:
            try:
                r = self.tag_adapter.parse(h.raw_tag)
            except TagParseError:
                doc.warnings.append(f"ISO 14617 device at {h.bbox.center}: tag {h.raw_tag!r} not parseable "
                                    f"by {self.tag_adapter.scheme}")
                continue
            if r.measured_variable:
                in_hit |= {id(s) for s in h.shapes}
                instruments.append(Instrument(
                    tag=r.raw, measured_variable=r.measured_variable, function=r.function_letters or "",
                    loop_number=r.loop_number or "", position=h.bbox.center, bbox=h.bbox))

        rest = [s for s in sym_shapes if id(s) not in in_hit]
        hit_boxes = [b for h in hits for b in [h.bbox] if any(id(s) in in_hit for s in h.shapes)]
        texts = [t for t in g.texts if not any(b.contains(t.center) for b in hit_boxes)]
        equipment, components, taken, n_val, n_eq = [], [], set(), {}, 0

        def is_equip_tag(t: str) -> bool:
            t = t.strip().upper()
            if _FALLBACK_EQUIP_TAG.match(t):
                return True
            try:
                return self.tag_adapter.parse(t).measured_variable is None
            except TagParseError:
                return False

        cand = [t for t in texts if is_equip_tag(t.text)]
        if rest:
            for rec in recognize_clusters(rest, gap=tol):
                if rec.symbol in VALVE_SYMBOLS:
                    k = n_val[rec.symbol.value] = n_val.get(rec.symbol.value, 0) + 1
                    components.append(InlineComponent(f"{rec.symbol.value}-{k:03d}", rec.symbol.value,
                                                      rec.bbox, rec.bbox.center))
                    continue
                size = max(rec.bbox.width, rec.bbox.height)
                near = [(_dist_to_bbox(t.center, rec.bbox), i) for i, t in enumerate(cand) if i not in taken]
                near = [x for x in near if x[0] <= 1.5 * size]
                if near:
                    _, i = min(near)
                    taken.add(i)
                    tag = cand[i].text.strip().upper()
                    etype = SYMBOL_EQUIPMENT_TYPE.get(rec.symbol) or TAG_PREFIX_EQUIPMENT_TYPE.get(tag[0], EquipmentType.OTHER)
                    equipment.append(Equipment(tag, etype, rec.symbol.value, rec.bbox))
                elif rec.symbol != SymbolType.UNKNOWN:
                    n_eq += 1
                    doc.warnings.append(f"{rec.symbol.value} at {rec.bbox.center} has no equipment tag")
                    equipment.append(Equipment(f"UNTAGGED-{n_eq:03d}", SYMBOL_EQUIPMENT_TYPE.get(rec.symbol, EquipmentType.OTHER),
                                               rec.symbol.value, rec.bbox))

        for comp in components:
            for ln in lines:
                if comp.bbox.contains(ln.path[0], tol) or comp.bbox.contains(ln.path[-1], tol):
                    ln.inline_components.append(comp.component_id)

        doc.metadata["iso_14617"] = [{"part": h.part, "name": h.name, "tag": h.raw_tag} for h in hits]
        doc.metadata["tag_scheme"] = self.tag_adapter.scheme
        self._res = dict(instruments=instruments, lines=lines, signals=signals,
                         components=components, equipment=equipment)
        return self._res

    def extract_instruments(self): return self._analyse()["instruments"]
    def extract_lines(self): return self._analyse()["lines"]
    def extract_equipment(self): return self._analyse()["equipment"]
    def extract_components(self): return self._analyse()["components"]
    def extract_signals(self): return self._analyse()["signals"]
