"""ANSI/ISA-5.1 tag deconstructor.

Format: [area-]<first letter>[modifier]<succeeding letters>[-]<loop number>[suffix]
Examples: FT-101A, PIC-202, 10-PDT-3001, LAHH 105, PSV-1001
"""
from __future__ import annotations

import re
from typing import Mapping, Optional

from pid_core.models import Instrument

MEASURED_VARIABLES: dict[str, str] = {
    "A": "Analysis", "B": "Burner/Combustion", "C": "User's choice",
    "D": "User's choice", "E": "Voltage", "F": "Flow", "G": "User's choice",
    "H": "Hand", "I": "Current", "J": "Power", "K": "Time/Schedule",
    "L": "Level", "M": "User's choice", "N": "User's choice",
    "O": "User's choice", "P": "Pressure", "Q": "Quantity", "R": "Radiation",
    "S": "Speed/Frequency", "T": "Temperature", "U": "Multivariable",
    "V": "Vibration", "W": "Weight/Force", "X": "Unclassified",
    "Y": "Event/State", "Z": "Position/Dimension",
}

# Letters that modify the first letter (ISA-5.1 Table 1)
FIRST_LETTER_MODIFIERS: dict[str, str] = {
    "D": "Differential", "F": "Ratio", "J": "Scan", "K": "Rate of change",
    "M": "Momentary", "Q": "Integrate/Totalize", "S": "Safety", "X": "X-axis",
}

FUNCTIONS: dict[str, str] = {
    "A": "Alarm", "C": "Control", "E": "Sensor/Primary element",
    "G": "Glass/Gauge/Viewing", "I": "Indicate", "R": "Record",
    "S": "Switch", "T": "Transmit", "V": "Valve/Damper/Louver",
    "Y": "Relay/Compute/Convert", "Z": "Driver/Actuator",
    "B": "User's choice", "N": "User's choice",
}

ALARM_QUALIFIERS = {"H": "High", "L": "Low", "M": "Middle"}

_TAG_RE = re.compile(
    r"""^\s*
    (?:(?P<area>[0-9A-Z]{1,4})-)??          # optional area/unit prefix
    (?P<letters>[A-Z]{2,5})                 # function block letters
    [\s-]?
    (?P<loop>\d{1,6})                       # loop number
    (?P<suffix>[A-Z])?                      # redundancy suffix
    \s*$""",
    re.VERBOSE,
)


class ISATagError(ValueError):
    pass


def _split_letters(
    letters: str,
    first_overrides: Optional[Mapping[str, str]] = None,
    function_overrides: Optional[Mapping[str, str]] = None,
):
    """Split e.g. 'PDIC' -> ('P', 'D', 'IC', []).  Heuristic, documented."""
    first = letters[0]
    first_map = {**MEASURED_VARIABLES, **(first_overrides or {})}
    func_map = {**FUNCTIONS, **(function_overrides or {})}
    if first not in first_map:
        raise ISATagError(f"Unknown measured-variable letter '{first}'")

    rest = letters[1:]
    modifier = None
    if rest and rest[0] in FIRST_LETTER_MODIFIERS and len(rest) > 1:
        # 'S' is ambiguous (PS = switch, PSV = safety valve): only a modifier
        # when followed by V or E (PSV, PSE).
        if rest[0] != "S" or rest[1] in "VE":
            modifier, rest = rest[0], rest[1:]

    # trailing H/L/M qualifiers (HH, LL, H, L)
    alarm_levels: list[str] = []
    while len(rest) > 1 and rest[-1] in ALARM_QUALIFIERS:
        alarm_levels.insert(0, rest[-1])
        rest = rest[:-1]
    if alarm_levels:
        alarm_levels = ["".join(alarm_levels)]

    for ch in rest:
        if ch not in func_map:
            raise ISATagError(f"Unknown function letter '{ch}' in '{letters}'")
    return first, modifier, rest, alarm_levels


def parse_tag(
    tag: str,
    first_letter_overrides: Optional[Mapping[str, str]] = None,
    function_overrides: Optional[Mapping[str, str]] = None,
) -> Instrument:
    """Parse an ISA-5.1 tag into an Instrument.

    Pass overrides to give project-specific meaning to User's Choice letters,
    e.g. first_letter_overrides={"N": "Nitrogen purge"}.
    """
    m = _TAG_RE.match(tag.upper())
    if not m:
        raise ISATagError(f"Not a valid ISA tag: {tag!r}")
    first, modifier, funcs, alarms = _split_letters(
        m["letters"], first_letter_overrides, function_overrides
    )
    return Instrument(
        tag=tag.strip().upper(),
        measured_variable=first,
        modifier=modifier,
        function=funcs,
        alarm_levels=alarms,
        loop_number=m["loop"],
        suffix=m["suffix"],
        area_prefix=m["area"],
    )


def compose_bubble_tag(texts: list[str]) -> str:
    """Join the text lines inside a bubble: ['FT', '101A'] -> 'FT-101A'.
    Texts must already be ordered top to bottom."""
    texts = [t.strip() for t in texts if t.strip()]
    if len(texts) >= 2 and not any(c.isdigit() for c in texts[0]) and any(c.isdigit() for c in texts[1]):
        return f"{texts[0]}-{''.join(texts[1:])}"
    return " ".join(texts)
