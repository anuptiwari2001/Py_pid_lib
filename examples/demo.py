"""End-to-end demo: write a DXF with a control loop, parse it with pid-isa, print JSON summary.
Run:  python examples/demo.py"""
import ezdxf

from pid_isa import ISAParser

doc = ezdxf.new(setup=True)
m = doc.modelspace()


def bubble(cx, cy, top, bottom, bar=False):
    m.add_circle((cx, cy), 1)
    if bar:
        m.add_line((cx - 1, cy), (cx + 1, cy))
    m.add_text(top, dxfattribs={"insert": (cx - 0.4, cy + 0.1), "height": 0.5})
    m.add_text(bottom, dxfattribs={"insert": (cx - 0.6, cy - 0.6), "height": 0.5})


bubble(10, 10, "FT", "101A")
bubble(20, 10, "FIC", "101", bar=True)
bubble(20, 2, "FCV", "101")
m.add_line((11, 10), (19, 10), dxfattribs={"linetype": "DASHED"})
m.add_line((20, 9), (20, 3))
m.add_line((19.8, 5.8), (20.2, 6.2))
m.add_line((19.8, 5.4), (20.2, 5.8))
m.add_line((0, 0), (30, 0))
m.add_text("FC", dxfattribs={"insert": (21.5, 2), "height": 0.5})
doc.saveas("demo_loop.dxf")

parser = ISAParser()
result = parser.parse_file("demo_loop.dxf")
for i in result.instruments:
    print(f"{i.tag:10} {i.location.value:8} fail-safe={i.fail_safe}")
for s in result.signals:
    print("signal:", s.signal_type.value, s.source, "->", s.target)
print("loops:", [l.loop_id for l in result.loops])
parser.export_json("demo_loop.json")
