"""ISA-5.1/5.3 drawing parser: bubbles -> Instruments, line styles -> signals."""
from __future__ import annotations

import statistics
from typing import Mapping, Optional

from pid_core.base_parser import BasePIDParser
from pid_core.models import (Instrument, PipingLine, SignalLine, SignalType)

from .isa_bubble_decoder import Bubble, detect_bubbles
from .isa_failsafe import attach_failsafe
from .isa_line_decoder import ClassifiedLine, classify_all_lines
from .isa_tag_parser import ISATagError, compose_bubble_tag, parse_tag


class ISAParser(BasePIDParser):
    standard = "ANSI/ISA-5.1"

    def __init__(self, tolerance: Optional[float] = None,
                 first_letter_overrides: Optional[Mapping[str, str]] = None,
                 function_overrides: Optional[Mapping[str, str]] = None,
                 marker_ratio: float = 0.25) -> None:
        super().__init__(tolerance)
        self.first_letter_overrides = first_letter_overrides
        self.function_overrides = function_overrides
        self.marker_ratio = marker_ratio
        self._bubbles: Optional[list[Bubble]] = None
        self._instruments: Optional[list[Instrument]] = None
        self._valid_bubbles: list[Bubble] = []
        self._classified: Optional[list[ClassifiedLine]] = None

    # -- shared analysis ----------------------------------------------------
    def _ensure_bubbles(self) -> list[Bubble]:
        if self._bubbles is None:
            self._bubbles = detect_bubbles(self.geometry)
        return self._bubbles

    def _ensure_instruments(self) -> list[Instrument]:
        """Decode bubbles once. Only bubbles carrying a valid ISA tag count as instruments
        (an equipment tag inside a circle, e.g. a pump, is not an instrument bubble)."""
        if self._instruments is None:
            out: list[Instrument] = []
            valid: list[Bubble] = []
            for b in self._ensure_bubbles():
                if not b.texts:
                    continue
                ordered = [t.text for t in sorted(b.texts, key=lambda t: (-t.center[1], t.center[0]))]
                tag = compose_bubble_tag(ordered)
                try:
                    ins = parse_tag(tag, self.first_letter_overrides, self.function_overrides)
                except ISATagError as exc:
                    self.document.warnings.append(f"bubble at {b.center}: {exc}")
                    continue
                ins.location, ins.position, ins.bbox = b.location, b.center, b.bbox
                out.append(ins)
                valid.append(b)
            if out:
                radii = [b.bbox.width / 2 for b in valid]
                outside = [t for t in self.geometry.texts
                           if not any(b.bbox.contains(t.center) for b in valid)]
                attach_failsafe(out, outside, max_dist=4 * statistics.median(radii))
            self._instruments, self._valid_bubbles = out, valid
        return self._instruments

    def _ensure_lines(self) -> list[ClassifiedLine]:
        if self._classified is None:
            self._ensure_instruments()
            consumed: set[int] = set()
            for b in self._valid_bubbles:
                consumed |= b.consumed
            self._classified = classify_all_lines(self.geometry.shapes, consumed, self.marker_ratio)
        return self._classified

    def parse_geometry(self, geometry):
        self._bubbles = self._classified = self._instruments = None
        self._valid_bubbles = []
        return super().parse_geometry(geometry)

    def instrument_bubbles(self) -> list[Bubble]:
        """Bubbles that decoded to a valid instrument tag."""
        self._ensure_instruments()
        return self._valid_bubbles

    # -- BasePIDParser API --------------------------------------------------
    def extract_instruments(self) -> list[Instrument]:
        return list(self._ensure_instruments())

    def classified_lines(self) -> list[ClassifiedLine]:
        """All line/polyline shapes (minus instrument-bubble parts) classified by signal type."""
        return self._ensure_lines()

    def extract_lines(self) -> list[PipingLine]:
        n = 0
        lines = []
        for c in self._ensure_lines():
            if c.signal_type == SignalType.PROCESS:
                n += 1
                lines.append(PipingLine(line_id=f"L{n:03d}", path=list(c.shape.points)))
        return lines

    def extract_signals(self) -> list[SignalLine]:
        n = 0
        out = []
        for c in self._ensure_lines():
            if c.signal_type != SignalType.PROCESS:
                n += 1
                out.append(SignalLine(c.signal_type, list(c.shape.points), line_id=f"S{n:03d}"))
        return out
