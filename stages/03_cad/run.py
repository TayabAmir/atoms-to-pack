"""Stage 3 - Module CAD (CadQuery).

Parametric 4S3P module: an aluminium heat-spreader block with bored
cell pockets and coolant channels, twelve 26650 cells, and nickel bus bars
that join each parallel group and chain the groups in series.

Outputs a STEP assembly (for any CAD/FEA tool) and one STL per part (for
the 3D viewer on the website). The 2D section at mid-height is what the
mesh stage (Gmsh) discretises.
"""
import json
import sys
from pathlib import Path

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import design as d  # noqa: E402

OUT = d.RESULTS / "03_cad"
OUT.mkdir(parents=True, exist_ok=True)


def block():
    body = cq.Workplane("XY").box(d.BLOCK_W, d.BLOCK_D, d.BLOCK_H)
    body = body.edges("|Z").fillet(4.0)
    pockets = (cq.Workplane("XY").workplane(offset=-d.BLOCK_H / 2)
               .pushPoints(d.cell_centres())
               .circle(d.CELL_D / 2 + d.HOLE_CLEARANCE).extrude(d.BLOCK_H))
    channels = (cq.Workplane("XY").workplane(offset=-d.BLOCK_H / 2)
                .pushPoints(d.channel_centres())
                .circle(d.CHANNEL_D / 2).extrude(d.BLOCK_H))
    return body.cut(pockets).cut(channels)


def cells():
    can = (cq.Workplane("XY").workplane(offset=-d.CELL_H / 2)
           .pushPoints(d.cell_centres()).circle(d.CELL_D / 2).extrude(d.CELL_H))
    return can.edges().fillet(1.0)


def busbars():
    """Nickel strips. Each parallel group (a column of 3 cells) gets a strip
    along y on the end where it links to its neighbour, and a cross strip
    joins the two columns. Series chain: top 0-1, bottom 1-2, top 2-3;
    pack terminals on the bottom of columns 0 and 3."""
    t, w = 0.3 * 3, 7.0  # drawn 3x thicker than the real 0.3 mm strip
    span_y = (d.N_PARALLEL - 1) * d.PITCH + w
    xs = [c[0] for c in d.cell_centres()[:: d.N_PARALLEL]]
    bars = cq.Workplane("XY")

    def strip(x, side, length_x=None):
        z = side * (d.CELL_H / 2 + t / 2)
        box = cq.Workplane("XY").box(length_x or w, span_y if length_x is None else w, t)
        return box.translate((x, 0, z)).val()

    for a, b_, side in ((0, 1, +1), (1, 2, -1), (2, 3, +1)):
        bars = bars.add(strip(xs[a], side)).add(strip(xs[b_], side))
        bars = bars.add(strip((xs[a] + xs[b_]) / 2, side, length_x=d.PITCH))
    for col in (0, 3):  # pack terminals
        bars = bars.add(strip(xs[col], -1))
    return bars


def main():
    parts = {"block": block(), "cells": cells(), "busbars": busbars()}
    colors = {"block": "gray", "cells": "seagreen", "busbars": "goldenrod"}

    asm = cq.Assembly(name="module_4s3p")
    for name, wp in parts.items():
        asm.add(wp, name=name, color=cq.Color(colors[name]))
        cq.exporters.export(wp, str(OUT / f"{name}.stl"), tolerance=0.1,
                            angularTolerance=0.3)
    asm.export(str(OUT / "module_4s3p.step"))

    vol_block = parts["block"].val().Volume()
    meta = {
        "layout": f"{d.N_SERIES}S{d.N_PARALLEL}P",
        "block_mm": [round(d.BLOCK_W, 1), round(d.BLOCK_D, 1), round(d.BLOCK_H, 1)],
        "block_volume_cm3": round(vol_block / 1000, 1),
        "block_mass_g": round(vol_block / 1000 * 2.70, 1),
        "cell_centres_mm": d.cell_centres(),
        "channel_centres_mm": d.channel_centres(),
        "pitch_mm": d.PITCH, "channel_d_mm": d.CHANNEL_D,
    }
    (OUT / "summary.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({k: v for k, v in meta.items() if "centres" not in k}))


if __name__ == "__main__":
    main()
