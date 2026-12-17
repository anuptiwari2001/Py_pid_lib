"""Unified object model shared by pid-isa, pid-pip and pid-iso."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

Point = tuple[float, float]


class EquipmentType(str, Enum):
    VESSEL = "vessel"
    COLUMN = "column"
    PUMP = "pump"
    COMPRESSOR = "compressor"
    HEAT_EXCHANGER = "heat_exchanger"
    TANK = "tank"
    OTHER = "other"


class InstrumentLocation(str, Enum):
    FIELD = "field"
    PANEL = "panel"
    BEHIND_PANEL = "behind_panel"
    DCS = "dcs"
    PLC = "plc"
    COMPUTER = "computer"
    UNKNOWN = "unknown"


class FailSafe(str, Enum):
    FO = "FO"  # fail open
    FC = "FC"  # fail closed
    FL = "FL"  # fail in last position
    FI = "FI"  # fail indeterminate


class SignalType(str, Enum):
    PROCESS = "process"
    PNEUMATIC = "pneumatic"
    ELECTRICAL = "electrical"
    HYDRAULIC = "hydraulic"
    CAPILLARY = "capillary"
    DATA_LINK = "data_link"
    ELECTROMAGNETIC = "electromagnetic"
    UNKNOWN = "unknown"


@dataclass
class BBox:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self) -> float:
        return self.x_max - self.x_min

    @property
    def height(self) -> float:
        return self.y_max - self.y_min

    @property
    def center(self) -> Point:
        return ((self.x_min + self.x_max) / 2, (self.y_min + self.y_max) / 2)

    def contains(self, p: Point, tol: float = 0.0) -> bool:
        return (self.x_min - tol <= p[0] <= self.x_max + tol
                and self.y_min - tol <= p[1] <= self.y_max + tol)

    def inflate(self, d: float) -> "BBox":
        return BBox(self.x_min - d, self.y_min - d, self.x_max + d, self.y_max + d)

    def intersects(self, o: "BBox") -> bool:
        return not (o.x_min > self.x_max or o.x_max < self.x_min
                    or o.y_min > self.y_max or o.y_max < self.y_min)

    def union(self, o: "BBox") -> "BBox":
        return BBox(min(self.x_min, o.x_min), min(self.y_min, o.y_min),
                    max(self.x_max, o.x_max), max(self.y_max, o.y_max))

    @staticmethod
    def from_points(pts) -> "BBox":
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return BBox(min(xs), min(ys), max(xs), max(ys))


@dataclass
class Nozzle:
    nozzle_id: str
    size_nps: Optional[str] = None
    position: Optional[Point] = None
    direction: str = ""          # "in", "out" or "" if unknown


@dataclass
class Equipment:
    tag: str
    type: EquipmentType = EquipmentType.OTHER
    symbol: str = ""             # recognised symbol name, e.g. "centrifugal_pump"
    bbox: Optional[BBox] = None
    nozzles: list[Nozzle] = field(default_factory=list)


@dataclass
class InlineComponent:
    """A symbol sitting in a pipe run (valve, PSV, ...). Becomes a graph node."""
    component_id: str
    symbol: str
    bbox: Optional[BBox] = None
    position: Optional[Point] = None


@dataclass
class PipingLine:
    line_id: str
    nps: Optional[str] = None
    service: Optional[str] = None
    spec_class: Optional[str] = None
    insulation_tracing: Optional[str] = None
    sequence: Optional[str] = None
    start_node: Optional[str] = None
    end_node: Optional[str] = None
    inline_components: list[str] = field(default_factory=list)
    path: list[Point] = field(default_factory=list)


@dataclass
class SignalLine:
    signal_type: SignalType
    path: list[Point] = field(default_factory=list)
    source: Optional[str] = None
    target: Optional[str] = None
    line_id: str = ""


@dataclass
class Instrument:
    tag: str                                  # full tag string, e.g. "FT-101A"
    measured_variable: str = ""               # first letter, e.g. "F"
    modifier: Optional[str] = None            # e.g. "D" in PDT
    function: str = ""                        # succeeding letters, e.g. "IC"
    alarm_levels: list[str] = field(default_factory=list)   # ["HH"]
    loop_number: str = ""
    suffix: Optional[str] = None              # A/B/C redundancy
    area_prefix: Optional[str] = None
    location: InstrumentLocation = InstrumentLocation.UNKNOWN
    fail_safe: Optional[FailSafe] = None
    position: Optional[Point] = None
    bbox: Optional[BBox] = None


@dataclass
class ControlLoop:
    loop_id: str
    primary_elements: list[Instrument] = field(default_factory=list)   # FE, TE
    transmitters: list[Instrument] = field(default_factory=list)       # FT, PT
    controllers: list[Instrument] = field(default_factory=list)        # FIC, PIC
    final_elements: list[Instrument] = field(default_factory=list)     # FCV, PCV
    others: list[Instrument] = field(default_factory=list)             # FI, FR, FAH ...


@dataclass
class PIDDocument:
    """Everything a parser extracted from one drawing."""
    standard: str = ""
    source: str = ""
    equipment: list[Equipment] = field(default_factory=list)
    lines: list[PipingLine] = field(default_factory=list)
    components: list[InlineComponent] = field(default_factory=list)
    instruments: list[Instrument] = field(default_factory=list)
    signals: list[SignalLine] = field(default_factory=list)
    loops: list[ControlLoop] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)
