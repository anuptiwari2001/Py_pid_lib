"""Pluggable tagging grammars. ISO 10628 / 14617 define symbol shapes, not tag lettering,
so tag parsing is delegated to adapters. Register your own with ``register_adapter``."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Mapping, Optional, Type


class TagParseError(ValueError):
    pass


@dataclass
class TagResult:
    raw: str
    scheme: str
    parts: dict[str, str] = field(default_factory=dict)
    levels: list[tuple[str, str]] = field(default_factory=list)   # ordered (aspect/level, value)
    measured_variable: Optional[str] = None
    measured_variable_name: Optional[str] = None
    function_letters: Optional[str] = None
    loop_number: Optional[str] = None


class TagAdapter(ABC):
    scheme: str = ""

    @abstractmethod
    def parse(self, tag: str) -> TagResult:
        """Return a TagResult or raise TagParseError."""

    def matches(self, tag: str) -> bool:
        try:
            self.parse(tag)
            return True
        except TagParseError:
            return False


# ------------------------------------------------------------------ IEC 81346
class IEC81346Adapter(TagAdapter):
    """Reference designation: ``==System =Function +Location -Device``
    e.g. ``==A1=B2+C3-K1``."""
    scheme = "IEC 81346"
    _TOKEN = re.compile(r"(==|=|\+|-)([A-Za-z0-9.]+)")
    _NAMES = {"==": "system", "=": "function", "+": "location", "-": "device"}

    def parse(self, tag: str) -> TagResult:
        s = re.sub(r"\s+", "", tag)
        toks = self._TOKEN.findall(s)
        if not toks or "".join(p + v for p, v in toks) != s:
            raise TagParseError(f"Not an IEC 81346 reference designation: {tag!r}")
        res = TagResult(raw=tag.strip(), scheme=self.scheme)
        for prefix, value in toks:
            name = self._NAMES[prefix]
            res.levels.append((name, value))
            res.parts.setdefault(name, value)
        return res


# --------------------------------------------------------------------- DIN 19227
DIN19227_VARIABLES = {     # simplified subset of the German first-letter table
    "D": "Dichte", "F": "Durchfluss", "L": "Füllstand", "M": "Feuchte", "P": "Druck",
    "Q": "Stoffeigenschaft (Qualität/Analyse)", "R": "Strahlungsgröße", "S": "Geschwindigkeit/Drehzahl",
    "T": "Temperatur", "U": "zusammengesetzte Größe", "V": "Viskosität", "W": "Gewicht/Kraft",
}
DIN19227_FUNCTIONS = {     # simplified subset of succeeding letters
    "A": "Meldung/Alarm", "C": "Regelung", "I": "Anzeige", "R": "Registrierung",
    "S": "Schalten", "Y": "Rechnen/Umformen",
}


class DIN19227Adapter(TagAdapter):
    """Process-control function letters, e.g. ``FIC 101``, ``TIR-204``.
    Tables are a simplified subset; pass overrides to extend them."""
    scheme = "DIN 19227"
    _RE = re.compile(r"^\s*(?P<letters>[A-Z]{2,5})[\s-]?(?P<num>\d{1,5})\s*$")

    def __init__(self, variables: Optional[Mapping[str, str]] = None,
                 functions: Optional[Mapping[str, str]] = None) -> None:
        self.variables = {**DIN19227_VARIABLES, **(variables or {})}
        self.functions = {**DIN19227_FUNCTIONS, **(functions or {})}

    def parse(self, tag: str) -> TagResult:
        m = self._RE.match(tag.upper())
        if not m:
            raise TagParseError(f"Not a DIN 19227 tag: {tag!r}")
        letters = m["letters"]
        if letters[0] not in self.variables:
            raise TagParseError(f"Unknown DIN 19227 variable letter {letters[0]!r}")
        bad = [c for c in letters[1:] if c not in self.functions]
        if bad:
            raise TagParseError(f"Unknown DIN 19227 function letter(s) {bad}")
        return TagResult(raw=tag.strip(), scheme=self.scheme,
                         parts={"letters": letters, "number": m["num"]},
                         measured_variable=letters[0], measured_variable_name=self.variables[letters[0]],
                         function_letters=letters[1:], loop_number=m["num"])


# ------------------------------------------------------------------------- KKS
class KKSAdapter(TagAdapter):
    """Kraftwerk-Kennzeichensystem (process-related identification), e.g.
    ``1LAB10AA010`` or ``10 LBA20 AP001 BP001``:

      F0 plant/unit digits | F1 system (3 letters + 2 digits) |
      F2 equipment unit (2 letters + 3 digits) | F3 component (1-2 letters + digits, optional)
    """
    scheme = "KKS"
    _RE = re.compile(r"""^\s*(?P<f0>\d{1,3})?\s*(?P<f1>[A-Z]{3}\d{2})\s*
                          (?P<f2>[A-Z]{2}\d{3})(?:\s*(?P<f3>[A-Z]{1,2}\d{0,3}))?\s*$""", re.VERBOSE)

    def parse(self, tag: str) -> TagResult:
        m = self._RE.match(tag.upper())
        if not m:
            raise TagParseError(f"Not a KKS identifier: {tag!r}")
        parts = {k: v for k, v in m.groupdict().items() if v}
        levels = [(k, v) for k, v in parts.items()]
        return TagResult(raw=tag.strip(), scheme=self.scheme, parts=parts, levels=levels)


# --------------------------------------------------------------------- registry
ADAPTERS: dict[str, Type[TagAdapter]] = {
    "iec81346": IEC81346Adapter, "din19227": DIN19227Adapter, "kks": KKSAdapter,
}


def register_adapter(name: str, cls: Type[TagAdapter]) -> None:
    ADAPTERS[name.lower()] = cls


def get_adapter(name: str, **kwargs) -> TagAdapter:
    try:
        return ADAPTERS[name.lower()](**kwargs)
    except KeyError:
        raise KeyError(f"Unknown tag adapter {name!r}; known: {sorted(ADAPTERS)}") from None
