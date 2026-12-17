"""Abstract interface every standard-specific parser implements."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Optional

from .connectivity import build_graph
from .geometry import DrawingGeometry
from .graph import PIDGraph
from .inputs import load_geometry
from .loops import build_control_loops
from .models import Equipment, InlineComponent, Instrument, PIDDocument, PipingLine, SignalLine


class BasePIDParser(ABC):
    standard: str = "generic"

    def __init__(self, tolerance: Optional[float] = None) -> None:
        self.tolerance = tolerance
        self.geometry: Optional[DrawingGeometry] = None
        self.document = PIDDocument(standard=self.standard)
        self.graph = PIDGraph()

    # ---- public API -------------------------------------------------------
    def parse_file(self, path: str, **loader_kwargs) -> PIDDocument:
        """Load a .dxf/.svg/.pdf/.xml drawing and parse it."""
        return self.parse_geometry(load_geometry(path, **loader_kwargs))

    def parse_geometry(self, geometry: DrawingGeometry) -> PIDDocument:
        self.geometry = geometry
        self.document = PIDDocument(standard=self.standard, source=geometry.source,
                                    warnings=list(geometry.warnings))
        self.document.equipment = self.extract_equipment()
        self.document.components = self.extract_components()
        self.document.instruments = self.extract_instruments()
        self.document.lines = self.extract_lines()
        self.document.signals = self.extract_signals()
        self.document.loops = build_control_loops(self.document.instruments)
        tol = self.tolerance or geometry.default_tolerance()
        self.graph = build_graph(self.document, tol)
        return self.document

    @abstractmethod
    def extract_instruments(self) -> list[Instrument]:
        """Instruments found in ``self.geometry``."""

    @abstractmethod
    def extract_lines(self) -> list[PipingLine]:
        """Process piping lines found in ``self.geometry``."""

    def extract_equipment(self) -> list[Equipment]:
        return []

    def extract_components(self) -> list[InlineComponent]:
        return []

    def extract_signals(self) -> list[SignalLine]:
        return []

    def export_json(self, path: Optional[str] = None, indent: int = 2) -> str:
        data = self.document.to_dict()
        data["graph"] = self.graph.to_dict()
        text = json.dumps(data, indent=indent, default=str)
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return text
