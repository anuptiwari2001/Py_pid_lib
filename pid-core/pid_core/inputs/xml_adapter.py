"""Neutral XML interchange schema -> DrawingGeometry.

    <Drawing units="mm">
      <Line x1="0" y1="0" x2="10" y2="0" linetype="DASHED" weight="0.25"/>
      <Circle cx="5" cy="5" r="1"/>
      <Polyline points="0,0 1,1 2,0" closed="false"/>
      <Text x="1" y="1" height="2.5">FT-101</Text>
    </Drawing>

Vendor XML (SmartPlant P&ID, etc.) should get its own loader registered with
``pid_core.inputs.register_loader('.xml', my_loader)``.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..geometry import DrawingGeometry, Shape, TextItem


def load_xml(path: str, **_) -> DrawingGeometry:
    root = ET.parse(path).getroot()
    geom = DrawingGeometry(source=path, units=root.get("units", ""))
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        common = dict(linetype=el.get("linetype", "CONTINUOUS"),
                      lineweight=float(el.get("weight")) if el.get("weight") else None,
                      layer=el.get("layer", ""))
        if tag == "Line":
            geom.shapes.append(Shape("line", [(float(el.get("x1")), float(el.get("y1"))),
                                              (float(el.get("x2")), float(el.get("y2")))], **common))
        elif tag == "Circle":
            geom.shapes.append(Shape("circle", center=(float(el.get("cx")), float(el.get("cy"))),
                                     radius=float(el.get("r")), **common))
        elif tag == "Polyline":
            pts = [tuple(float(v) for v in p.split(",")) for p in el.get("points", "").split()]
            closed = el.get("closed", "false").lower() == "true"
            geom.shapes.append(Shape("polygon" if closed else "polyline", pts, **common))
        elif tag == "Text":
            geom.texts.append(TextItem((el.text or "").strip(), (float(el.get("x")), float(el.get("y"))),
                                       float(el.get("height", 1.0))))
    return geom
