"""ISO 10628-2 equipment / valve symbol recognition (rule based)."""
from __future__ import annotations

from typing import Callable, Optional

from pid_core.geometry import Shape
from pid_core.symbols import (Recognition, SymbolFeatures, SymbolType, cluster_shapes,
                              extract_features, recognize_vessel_like)

Rule = Callable[[SymbolFeatures], SymbolType]


def recognize_iso_symbol(f: SymbolFeatures) -> SymbolType:
    if f.has_bowtie:
        if f.has_arrow:
            return SymbolType.CONTROL_VALVE        # valve body with an arrow through it
        if f.has_vertical_bar:
            return SymbolType.GATE_VALVE           # valve triangles with a vertical bar
        if f.center_dot:
            return SymbolType.CHECK_VALVE          # valve triangles with a centre dot
        if f.center_ring:
            return SymbolType.GLOBE_VALVE
        return SymbolType.VALVE                    # plain valve, type not distinguishable
    if f.n_circles >= 1 and f.has_chevron_in_circle:
        return SymbolType.PUMP                     # circle with internal flow chevron
    return recognize_vessel_like(f)


def recognize_clusters(shapes: list[Shape], gap: float = 0.0, rule: Rule = recognize_iso_symbol,
                       tol: Optional[float] = None) -> list[Recognition]:
    out = []
    for cluster in cluster_shapes(shapes, gap):
        f = extract_features(cluster, tol)
        sym = rule(f)
        out.append(Recognition(sym, 0.0 if sym == SymbolType.UNKNOWN else 0.8, f.bbox, cluster))
    return out
