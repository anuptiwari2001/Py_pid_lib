"""Drawing ingestion adapters: file -> DrawingGeometry."""
from __future__ import annotations

import os
from typing import Callable

from ..geometry import DrawingGeometry

Loader = Callable[..., DrawingGeometry]
_LOADERS: dict[str, Loader] = {}


def register_loader(extension: str, loader: Loader) -> None:
    """Register a loader for a file extension (e.g. '.xml') -- use this for vendor formats."""
    _LOADERS[extension.lower()] = loader


def load_geometry(path: str, **kwargs) -> DrawingGeometry:
    ext = os.path.splitext(path)[1].lower()
    if ext not in _LOADERS:
        raise ValueError(f"No loader registered for '{ext}'. Known: {sorted(_LOADERS)}")
    return _LOADERS[ext](path, **kwargs)


def _register_defaults() -> None:
    from .dxf_adapter import load_dxf
    from .pdf_adapter import load_pdf
    from .svg_adapter import load_svg
    from .xml_adapter import load_xml
    register_loader(".dxf", load_dxf)
    register_loader(".svg", load_svg)
    register_loader(".pdf", load_pdf)
    register_loader(".xml", load_xml)


_register_defaults()
