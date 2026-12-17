"""Fail-safe code decoder: FO / FC / FL / FI."""
from __future__ import annotations

import re
from typing import Optional

from pid_core.geometry import TextItem, dist
from pid_core.models import FailSafe, Instrument

_CODES = {"FO": FailSafe.FO, "FC": FailSafe.FC, "FL": FailSafe.FL, "FI": FailSafe.FI}
_WORDS = {"FAIL OPEN": FailSafe.FO, "FAIL CLOSE": FailSafe.FC, "FAIL CLOSED": FailSafe.FC,
          "FAIL LAST": FailSafe.FL, "FAIL IN LAST POSITION": FailSafe.FL,
          "FAIL INDETERMINATE": FailSafe.FI}


def parse_failsafe(text: str) -> Optional[FailSafe]:
    """'FC', '(FO)', 'F.C.', 'Fail Closed' -> FailSafe; anything else -> None."""
    t = re.sub(r"\s+", " ", re.sub(r"[().\[\]]", "", text.upper())).strip()
    if t in _CODES:
        return _CODES[t]
    return _WORDS.get(t)


def find_failsafe_texts(texts: list[TextItem]) -> list[tuple[TextItem, FailSafe]]:
    return [(t, fs) for t in texts if (fs := parse_failsafe(t.text))]


def attach_failsafe(instruments: list[Instrument], texts: list[TextItem], max_dist: float) -> int:
    """Attach each fail-safe annotation to the nearest actuated element (function V/Z),
    falling back to the nearest instrument. Returns the number attached."""
    n = 0
    for t, fs in find_failsafe_texts(texts):
        pool = [i for i in instruments if i.position is not None and dist(i.position, t.center) <= max_dist]
        if not pool:
            continue
        valves = [i for i in pool if "V" in i.function or "Z" in i.function]
        target = min(valves or pool, key=lambda i: dist(i.position, t.center))
        target.fail_safe = fs
        n += 1
    return n
