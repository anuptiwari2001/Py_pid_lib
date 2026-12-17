"""Group instruments into control loops by (area, measured variable, loop number)."""
from __future__ import annotations

from collections import defaultdict

from .models import ControlLoop, Instrument


def build_control_loops(instruments: list[Instrument], min_members: int = 2) -> list[ControlLoop]:
    groups: dict[tuple, list[Instrument]] = defaultdict(list)
    for i in instruments:
        if i.measured_variable and i.loop_number:
            groups[(i.area_prefix or "", i.measured_variable, i.loop_number)].append(i)
    loops = []
    for (area, var, num), members in groups.items():
        if len(members) < min_members:
            continue
        loop = ControlLoop(loop_id=f"{area + '-' if area else ''}{var}-{num}")
        for m in members:
            fn = m.function
            if "V" in fn or "Z" in fn:
                loop.final_elements.append(m)       # FV, FCV, PCV, XZ
            elif "C" in fn:
                loop.controllers.append(m)          # FIC, PIC
            elif "T" in fn:
                loop.transmitters.append(m)         # FT, PT
            elif fn == "E":
                loop.primary_elements.append(m)     # FE, TE
            else:
                loop.others.append(m)               # FI, FR, FAH ...
        loops.append(loop)
    return loops
