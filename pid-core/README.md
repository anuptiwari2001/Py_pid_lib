# pidkit-core

Unified object model, connectivity graph (`PIDGraph`), and drawing input adapters (`.dxf`, `.svg`, `.pdf`, `.xml`, OCR) for P&ID parsing.

Part of the [Py_pid_lib](https://github.com/anuptiwari2001/Py_pid_lib) monorepo.

## Installation

```bash
pip install pidkit-core
```

Optional extras:

```bash
pip install "pidkit-core[svg,pdf,ocr]"
```

## Usage

```python
from pid_core import BasePIDParser, PIDGraph
```
