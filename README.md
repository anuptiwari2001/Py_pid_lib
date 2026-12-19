# P&ID parsing libraries

![pidkit demo](assets/demo-v2.gif)

Four Python libraries (monorepo) for parsing Piping & Instrumentation Diagrams across
**ISA-5.1/5.3**, **PIP PIC001** and **ISO 10628 / 14617**. Standard-specific rules live in
their own package; everything converges on one unified model in `pid-core`.

```
 .dxf / .svg / .pdf / .xml  ->  pid_core.inputs  ->  DrawingGeometry (shapes + text, y up)
                                                         |
                      +----------------+-----------------+
                   pid-isa          pid-pip           pid-iso
                      +----------------+-----------------+
                                       v
              pid-core: PIDDocument (Equipment, PipingLine, Instrument, ControlLoop,
                        InlineComponent, SignalLine) + PIDGraph (networkx DiGraph)
```

| Package | PyPI Name | Contents |
|---|---|---|
| `pid-core` | `pidkit-core` | `models`, `graph` (PIDGraph), `base_parser` (BasePIDParser), `geometry`, `symbols` (feature extraction), `connectivity`, `loops`, `inputs/` (DXF, SVG, PDF, XML, OCR) |
| `pid-isa` | `pidkit-isa` | `isa_tag_parser`, `isa_bubble_decoder`, `isa_line_decoder`, `isa_failsafe`, `ISAParser` |
| `pid-pip` | `pidkit-pip` | `pip_line_parser`, `pip_symbol_recognizer`, `pip_isa_wrapper` (line weights, off-page connectors, legend), `PIPParser` |
| `pid-iso` | `pidkit-iso` | `iso_10628_parser`, `iso_14617_parser` (registry), `iso_tag_adapter` (IEC 81346, DIN 19227, KKS), `ISOParser` |

## Install & test

From PyPI:
```bash
pip install pidkit-pip          # installs pidkit-core and pidkit-isa automatically
pip install pidkit-iso          # installs pidkit-core automatically
```

From source (editable):
```bash
pip install -e pid-core -e pid-isa -e pid-pip -e pid-iso
pip install pytest pymupdf svgpathtools shapely      # optional extras
for d in pid-core pid-isa pid-pip pid-iso; do (cd $d && pytest -q tests); done
python examples/demo.py
```

## Usage
```python
from pid_pip import PIPParser
p = PIPParser()
doc = p.parse_file("sheet1.dxf")          # also .svg / .pdf / .xml
doc.equipment, doc.lines, doc.instruments, doc.loops
p.graph.paths("P-101", "V-201")           # topology
p.export_json("sheet1.json")
```

```python
from pid_iso import ISOParser, KKSAdapter
ISOParser(tag_adapter=KKSAdapter()).parse_file("sheet.dxf")
```

## Honest limitations (read before production use)
* **Symbol recognition is rule-based geometry** (circles, triangles, bow-ties, arcs, zig-zags...).
  Rules are in `recognize_pip_symbol` / `recognize_iso_symbol`; thresholds assume clean vector
  drawings. Swap in your own `rule=` or extend `SymbolFeatures` for your drafting standard.
* Symbols that **touch each other** merge into one cluster; keep small gaps or tune `tolerance`.
* Pipes vs symbol internals are split by length (`pipe_min_length`, auto = 2.5 x median
  closed-shape size). Set it explicitly for your drawings.
* A pipe drawn continuously *through* a valve is not split; the valve is attached to the line
  (`inline_components`) but only appears as a graph node when the pipe is split at the valve.
* **ISO 14617 defaults are generic** (any labelled circle = Part 5 device, labelled rectangle =
  Part 6 function). Register your project's real symbols with `Iso14617Registry.register`.
* DIN 19227 and KKS tables are **simplified subsets**; extend via adapter overrides.
* `ISAParser` letter splitting is heuristic (`S` is a modifier only before `V`/`E`: `PSV` vs `PS`).
* SVG: only `translate()` transforms; PDF: vector pages only (raster -> `inputs.ocr` + your own
  symbol detection). Vendor XML (SmartPlant etc.) needs a loader via `register_loader`.
* Not implemented: raster symbol detection, curved-pipe bulges in DXF polylines, multi-sheet merge.

## License

Copyright © 2026 Anupam Tiwari. Released under the [MIT License](LICENSE).
