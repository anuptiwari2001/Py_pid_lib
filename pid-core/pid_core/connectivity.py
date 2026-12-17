"""Snap line endpoints to equipment / instruments / junctions and build the graph."""
from __future__ import annotations

from .geometry import dist
from .graph import PIDGraph
from .models import PIDDocument, Point


class _Snapper:
    def __init__(self, doc: PIDDocument, graph: PIDGraph, tol: float):
        self.doc, self.g, self.tol = doc, graph, tol
        self.junctions: list[tuple[Point, str]] = []

    def node_at(self, p: Point) -> str:
        tol = self.tol
        for ins in self.doc.instruments:
            if ins.bbox is not None and ins.bbox.contains(p, tol):
                return ins.tag
        for eq in self.doc.equipment:
            for n in eq.nozzles:
                if n.position is not None and dist(n.position, p) <= tol:
                    return f"{eq.tag}.{n.nozzle_id}"
        for eq in self.doc.equipment:
            if eq.bbox is not None and eq.bbox.contains(p, tol):
                return eq.tag
        for comp in self.doc.components:
            if comp.bbox is not None and comp.bbox.contains(p, tol):
                return comp.component_id
        for q, nid in self.junctions:
            if dist(p, q) <= tol:
                return nid
        nid = f"J{len(self.junctions) + 1:03d}"
        self.junctions.append((p, nid))
        self.g.add_junction(nid, position=p)
        return nid


def build_graph(doc: PIDDocument, tol: float) -> PIDGraph:
    g = PIDGraph()
    for eq in doc.equipment:
        g.add_equipment(eq)
    for comp in doc.components:
        g.add_component(comp)
    for ins in doc.instruments:
        g.add_instrument(ins)
    snap = _Snapper(doc, g, tol)
    for line in doc.lines:
        if len(line.path) >= 2:
            line.start_node = line.start_node or snap.node_at(line.path[0])
            line.end_node = line.end_node or snap.node_at(line.path[-1])
        g.add_line(line)
    for sig in doc.signals:
        if len(sig.path) >= 2:
            sig.source = sig.source or snap.node_at(sig.path[0])
            sig.target = sig.target or snap.node_at(sig.path[-1])
        g.add_signal(sig)
    return g
