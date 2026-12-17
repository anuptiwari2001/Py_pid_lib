# pidkit-isa

ISA-5.1 / ISA-5.3 standard-specific P&ID parsing on top of `pidkit-core`: tag parsing, bubble decoding, line decoding, fail-safe extraction, and `ISAParser`.

Part of the [Py_pid_lib](https://github.com/anuptiwari2001/Py_pid_lib) monorepo.

## Installation

```bash
pip install pidkit-isa
```

## Usage

```python
from pid_isa import ISAParser

parser = ISAParser()
doc = parser.parse_file("sheet1.dxf")
```
