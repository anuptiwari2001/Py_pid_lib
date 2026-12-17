"""PIP PIC001 graphical symbol recognition (rule based, geometric heuristics).

Rules look at ``SymbolFeatures`` (see pid_core.symbols). They encode simple
shape signatures; adjust thresholds or pass your own ``rule`` for site symbols.
"""
from __future__ import annotations

from typing import Callable, Optional

from pid_core.geometry import Shape
from pid_core.symbols import (Recognition, SymbolFeatures, SymbolType, cluster_shapes,
                              extract_features, recognize_vessel_like)

Rule = Callable[[SymbolFeatures], SymbolType]


def recognize_pip_symbol(f: SymbolFeatures) -> SymbolType:
    # --- valves ---------------------------------------------------------
    if f.has_bowtie:
        if f.has_zigzag:
            return SymbolType.PSV                  # spring-loaded PSV
        if f.has_dome:
            return SymbolType.CONTROL_VALVE        # dome / diaphragm actuator
        if f.center_ring:
            return SymbolType.GLOBE_VALVE          # bow-tie with centre circle
        return SymbolType.GATE_VALVE               # plain two-triangle valve
    if f.n_triangles >= 1 and f.has_zigzag:
        return SymbolType.PSV                      # angle-type PSV with spring
    if f.n_triangles == 1 and f.n_lines >= 1 and f.n_circles == 0 and f.n_rects == 0:
        return SymbolType.CHECK_VALVE              # triangle + seat bar
    # --- rotating equipment --------------------------------------------
    if f.n_circles >= 1:
        if f.has_tangent_outlet:
            return SymbolType.CENTRIFUGAL_PUMP     # circle + tangential outlet
        if f.has_inner_rect_in_circle:
            return SymbolType.RECIPROCATING_PUMP   # circle with piston/cylinder block
        if f.n_circles == 1 and f.n_diagonal_lines >= 2 and f.n_rects == 0:
            return SymbolType.CENTRIFUGAL_COMPRESSOR   # circle + converging lines
    # --- vessels, columns, tanks, exchangers ---------------------------
    return recognize_vessel_like(f)


def recognize_clusters(shapes: list[Shape], gap: float = 0.0, rule: Rule = recognize_pip_symbol,
                       tol: Optional[float] = None) -> list[Recognition]:
    out = []
    for cluster in cluster_shapes(shapes, gap):
        f = extract_features(cluster, tol)
        sym = rule(f)
        out.append(Recognition(sym, 0.0 if sym == SymbolType.UNKNOWN else 0.8, f.bbox, cluster))
    return out
