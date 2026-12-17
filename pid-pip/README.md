# pidkit-pip

PIP PIC001 standard-specific P&ID parsing on top of `pidkit-core` and `pidkit-isa`: piping line parsing, symbol recognition, line weights, off-page connectors, legend parsing, and `PIPParser`.

Part of the [Py_pid_lib](https://github.com/anuptiwari2001/Py_pid_lib) monorepo.

## Installation

```bash
pip install pidkit-pip
```

## Usage

```python
from pid_pip import PIPParser

p = PIPParser()
doc = p.parse_file("sheet1.dxf")
p.graph.paths("P-101", "V-201")
```
