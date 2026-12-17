"""ISO 14617 Part 5 (measurement/control devices) and Part 6 (abstract functions).

The symbol library is DATA, not hard-coded knowledge of the standard: a registry of
(part, name, predicate over SymbolFeatures). The defaults below are deliberately
generic -- register the exact shapes of your project's ISO 14617 symbol sheet with
``Iso14617Registry.register``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from pid_core.geometry import DrawingGeometry, Shape, TextItem
from pid_core.models import BBox
from pid_core.symbols import SymbolFeatures, cluster_shapes, extract_features

# Convenience decoding of a leading variable letter (same convention as ISA/DIN).
VARIABLE_LETTERS = {
    "A": "analysis", "D": "density", "F": "flow", "L": "level", "P": "pressure",
    "S": "speed", "T": "temperature", "V": "vibration", "W": "weight", "Z": "position",
}


@dataclass
class Iso14617Symbol:
    part: int                                   # 5 = devices, 6 = abstract functions
    name: str
    predicate: Callable[[SymbolFeatures], bool]


DEFAULT_SYMBOLS = [
    Iso14617Symbol(5, "measuring / control device (generic)",
                   lambda f: f.n_shapes == 1 and f.n_circles == 1),
    Iso14617Symbol(6, "abstract measuring / control function (generic)",
                   lambda f: f.n_shapes == 1 and f.n_rects == 1),
]


class Iso14617Registry:
    def __init__(self, symbols: Optional[list[Iso14617Symbol]] = None) -> None:
        self.symbols = list(DEFAULT_SYMBOLS if symbols is None else symbols)

    def register(self, symbol: Iso14617Symbol, first: bool = True) -> None:
        self.symbols.insert(0, symbol) if first else self.symbols.append(symbol)

    def match(self, f: SymbolFeatures) -> Optional[Iso14617Symbol]:
        return next((s for s in self.symbols if s.predicate(f)), None)


@dataclass
class Iso14617Hit:
    part: int
    name: str
    bbox: BBox
    texts: list[str] = field(default_factory=list)       # top-to-bottom
    variable: Optional[str] = None
    variable_name: Optional[str] = None
    shapes: list[Shape] = field(default_factory=list)

    @property
    def raw_tag(self) -> str:
        t = self.texts
        if len(t) >= 2 and not any(c.isdigit() for c in t[0]) and any(c.isdigit() for c in t[1]):
            return f"{t[0]} {''.join(t[1:])}"
        return " ".join(t)


def parse_iso14617(geom: DrawingGeometry, shapes: Optional[list[Shape]] = None,
                   registry: Optional[Iso14617Registry] = None, gap: float = 0.0) -> list[Iso14617Hit]:
    registry = registry or Iso14617Registry()
    hits = []
    for cluster in cluster_shapes(shapes if shapes is not None else geom.shapes, gap):
        f = extract_features(cluster)
        sym = registry.match(f)
        if sym is None:
            continue
        texts = [t.text.strip() for t in sorted(geom.texts_in(f.bbox), key=lambda t: -t.center[1])]
        if not texts:
            continue                      # an unlabelled shape is not a device/function symbol
        var = texts[0][0].upper() if texts and texts[0] and texts[0][0].isalpha() else None
        hits.append(Iso14617Hit(sym.part, sym.name, f.bbox, texts, var,
                                VARIABLE_LETTERS.get(var) if var else None, cluster))
    return hits
