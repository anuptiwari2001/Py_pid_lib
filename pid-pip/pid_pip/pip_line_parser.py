"""PIP line-number parser: ``3"-P-1011-CS150-H``, ``4"-HC-2041-A1A-ET``.

Format: NPS - service code - sequence number - piping material class [- insulation/tracing]
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Optional

from pid_core.models import PipingLine

DEFAULT_SERVICE_CODES: dict[str, str] = {
    "P": "Process", "HC": "Hydrocarbon", "PW": "Process water", "CW": "Cooling water",
    "SW": "Service water", "ST": "Steam", "CD": "Condensate", "IA": "Instrument air",
    "PA": "Plant air", "N": "Nitrogen", "FG": "Fuel gas", "FL": "Flare", "D": "Drain",
    "V": "Vent",
}
DEFAULT_INSULATION_CODES: dict[str, str] = {
    "H": "Hot insulation", "C": "Cold insulation", "P": "Personnel protection",
    "N": "No insulation", "ET": "Electric traced", "ST": "Steam traced",
}

_LINE_RE = re.compile(
    r"""^\s*
    (?P<nps>\d+(?:[-\s]\d+/\d+|/\d+|\.\d+)?)\s*(?:"|”|''|IN\b)?    # 3"  1-1/2"  0.75"
    \s*-\s*(?P<service>[A-Z]{1,4})
    \s*-\s*(?P<seq>\d{1,6})
    \s*-\s*(?P<spec>[A-Z0-9]{2,6})
    (?:\s*-\s*(?P<ins>[A-Z]{1,3}))?
    \s*$""",
    re.VERBOSE | re.IGNORECASE,
)


class PIPLineTagError(ValueError):
    pass


@dataclass
class PIPLineTag:
    raw: str
    nps: str
    service: str
    service_description: Optional[str]
    sequence: str
    spec_class: str
    insulation_tracing: Optional[str]
    insulation_description: Optional[str]

    @property
    def line_id(self) -> str:
        parts = [self.nps, self.service, self.sequence, self.spec_class]
        if self.insulation_tracing:
            parts.append(self.insulation_tracing)
        return "-".join(parts)

    def to_line(self, path=None) -> PipingLine:
        return PipingLine(line_id=self.line_id, nps=self.nps, service=self.service,
                          spec_class=self.spec_class, insulation_tracing=self.insulation_tracing,
                          sequence=self.sequence, path=list(path or []))


def parse_pip_line_tag(text: str,
                       service_codes: Optional[Mapping[str, str]] = None,
                       insulation_codes: Optional[Mapping[str, str]] = None) -> PIPLineTag:
    m = _LINE_RE.match(text.replace("\u2033", '"'))
    if not m:
        raise PIPLineTagError(f"Not a PIP line number: {text!r}")
    svc = {**DEFAULT_SERVICE_CODES, **(service_codes or {})}
    ins_map = {**DEFAULT_INSULATION_CODES, **(insulation_codes or {})}
    service = m["service"].upper()
    ins = m["ins"].upper() if m["ins"] else None
    return PIPLineTag(
        raw=text.strip(),
        nps=f'{m["nps"].replace(" ", "-")}"',
        service=service,
        service_description=svc.get(service),
        sequence=m["seq"],
        spec_class=m["spec"].upper(),
        insulation_tracing=ins,
        insulation_description=ins_map.get(ins) if ins else None,
    )


def is_pip_line_tag(text: str) -> bool:
    try:
        parse_pip_line_tag(text)
        return True
    except PIPLineTagError:
        return False
