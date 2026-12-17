"""Directed connectivity graph (networkx) for P&ID topology."""
from __future__ import annotations

from enum import Enum
from typing import Iterable, Optional

import networkx as nx

from .models import Equipment, InlineComponent, Instrument, PipingLine, SignalLine


class NodeKind(str, Enum):
    EQUIPMENT = "equipment"
    NOZZLE = "nozzle"
    JUNCTION = "junction"
    COMPONENT = "component"
    INSTRUMENT_PORT = "instrument_port"


class PIDGraph:
    """Nodes: equipment, nozzles, line junctions, instrument ports.
    Edges: ``kind='piping'`` (physical pipe) or ``kind='signal'``."""

    def __init__(self) -> None:
        self.g = nx.DiGraph()

    # ---- construction ---------------------------------------------------
    def add_node(self, node_id: str, kind: NodeKind, **attrs) -> str:
        if node_id not in self.g:
            self.g.add_node(node_id, kind=kind.value, **attrs)
        return node_id

    def add_equipment(self, eq: Equipment) -> None:
        self.add_node(eq.tag, NodeKind.EQUIPMENT, type=eq.type.value)
        for n in eq.nozzles:
            nid = f"{eq.tag}.{n.nozzle_id}"
            self.add_node(nid, NodeKind.NOZZLE, equipment=eq.tag, position=n.position)
            if n.direction == "in":
                self.g.add_edge(nid, eq.tag, kind="internal")
            elif n.direction == "out":
                self.g.add_edge(eq.tag, nid, kind="internal")

    def add_instrument(self, ins: Instrument) -> None:
        self.add_node(ins.tag, NodeKind.INSTRUMENT_PORT, location=ins.location.value)

    def add_component(self, comp: InlineComponent) -> None:
        self.add_node(comp.component_id, NodeKind.COMPONENT, symbol=comp.symbol)

    def add_junction(self, node_id: str, position=None) -> str:
        return self.add_node(node_id, NodeKind.JUNCTION, position=position)

    def add_line(self, line: PipingLine) -> None:
        if line.start_node and line.end_node:
            self.g.add_edge(line.start_node, line.end_node, kind="piping", line_id=line.line_id,
                            nps=line.nps, service=line.service, spec_class=line.spec_class)

    def add_signal(self, sig: SignalLine) -> None:
        if sig.source and sig.target:
            self.g.add_edge(sig.source, sig.target, kind="signal",
                            signal_type=sig.signal_type.value, line_id=sig.line_id)

    # ---- queries --------------------------------------------------------
    def upstream(self, node: str) -> set[str]:
        return nx.ancestors(self.g, node)

    def downstream(self, node: str) -> set[str]:
        return nx.descendants(self.g, node)

    def paths(self, a: str, b: str) -> list[list[str]]:
        return list(nx.all_simple_paths(self.g, a, b))

    def components(self) -> list[set[str]]:
        return [set(c) for c in nx.weakly_connected_components(self.g)]

    def nodes_of_kind(self, kind: NodeKind) -> list[str]:
        return [n for n, d in self.g.nodes(data=True) if d.get("kind") == kind.value]

    def to_dict(self) -> dict:
        return {
            "nodes": [{"id": n, **d} for n, d in self.g.nodes(data=True)],
            "edges": [{"source": u, "target": v, **d} for u, v, d in self.g.edges(data=True)],
        }
