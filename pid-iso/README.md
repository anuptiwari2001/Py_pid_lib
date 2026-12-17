# pidkit-iso

ISO 10628 / ISO 14617 standard-specific P&ID parsing on top of `pidkit-core`, including IEC 81346, DIN 19227, and KKS tag adapters (`ISOParser`).

Part of the [Py_pid_lib](https://github.com/anuptiwari2001/Py_pid_lib) monorepo.

## Installation

```bash
pip install pidkit-iso
```

## Usage

```python
from pid_iso import ISOParser, KKSAdapter

doc = ISOParser(tag_adapter=KKSAdapter()).parse_file("sheet.dxf")
```
