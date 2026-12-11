"""Stage 4 - Meshing (Gmsh).

Builds the module's mid-height cross-section with the OpenCASCADE kernel,
fragments it so the cell/holder interfaces are shared (conforming mesh),
tags the regions and boundaries as physical groups and meshes it with
triangles that are refined around the thin walls next to the coolant channels.

Physical groups (used by the FEniCSx solver):
  surfaces: 1 = aluminium holder, 101..112 = cells
  curves:   201 = coolant channel walls, 202 = outer walls
Units: metres.
"""
import json
import sys
from pathlib import Path

import gmsh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import design as d  # noqa: E402

OUT = d.RESULTS / "04_mesh"
OUT.mkdir(parents=True, exist_ok=True)
MM = 1e-3
HOLDER, CELL0, CHANNEL, OUTER = 1, 101, 201, 202


def main(h_max=2.0, h_min=0.6):
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("module_section")
    occ = gmsh.model.occ

    w, dpt = d.BLOCK_W * MM, d.BLOCK_D * MM
    rect = occ.addRectangle(-w / 2, -dpt / 2, 0, w, dpt, roundedRadius=4.0 * MM)
    cells = [occ.addDisk(x * MM, y * MM, 0, d.CELL_D / 2 * MM, d.CELL_D / 2 * MM)
             for x, y in d.cell_centres()]
    chans = [occ.addDisk(x * MM, y * MM, 0, d.CHANNEL_D / 2 * MM, d.CHANNEL_D / 2 * MM)
             for x, y in d.channel_centres()]
    holder, _ = occ.cut([(2, rect)], [(2, c) for c in chans])
    out, out_map = occ.fragment(holder, [(2, c) for c in cells])
    occ.synchronize()

    # Identify which fragment is a cell by its centre of mass
    centres = d.cell_centres()
    cell_tags, holder_tags = {}, []
    for dim, tag in out:
        cx, cy, _ = occ.getCenterOfMass(dim, tag)
        match = [i for i, (x, y) in enumerate(centres)
                 if abs(cx - x * MM) < 1e-4 and abs(cy - y * MM) < 1e-4]
        if match:
            cell_tags[match[0]] = tag
        else:
            holder_tags.append(tag)
    gmsh.model.addPhysicalGroup(2, holder_tags, HOLDER, name="holder")
    for i, tag in sorted(cell_tags.items()):
        gmsh.model.addPhysicalGroup(2, [tag], CELL0 + i, name=f"cell_{i}")

    # Boundary curves: channels are circles of radius CHANNEL_D/2, rest is outer
    chan_curves, outer_curves = [], []
    for dim, tag in gmsh.model.getBoundary([(2, t) for t in holder_tags],
                                           oriented=False):
        x, y, _ = occ.getCenterOfMass(1, tag)
        on_channel = any(abs(x - cx * MM) < 1e-4 and abs(y - cy * MM) < 1e-4
                         for cx, cy in d.channel_centres())
        (chan_curves if on_channel else outer_curves).append(tag)
    # interface curves between cells and holder are internal, drop them
    cell_bnd = {t for _, t in gmsh.model.getBoundary([(2, t) for t in cell_tags.values()],
                                                    oriented=False)}
    outer_curves = [c for c in outer_curves if c not in cell_bnd]
    gmsh.model.addPhysicalGroup(1, chan_curves, CHANNEL, name="channels")
    gmsh.model.addPhysicalGroup(1, outer_curves, OUTER, name="outer")

    # Size field: fine near the channel walls, coarse elsewhere
    f_dist = gmsh.model.mesh.field.add("Distance")
    gmsh.model.mesh.field.setNumbers(f_dist, "CurvesList", chan_curves)
    f_thr = gmsh.model.mesh.field.add("Threshold")
    gmsh.model.mesh.field.setNumber(f_thr, "InField", f_dist)
    gmsh.model.mesh.field.setNumber(f_thr, "SizeMin", h_min * MM)
    gmsh.model.mesh.field.setNumber(f_thr, "SizeMax", h_max * MM)
    gmsh.model.mesh.field.setNumber(f_thr, "DistMin", 1.0 * MM)
    gmsh.model.mesh.field.setNumber(f_thr, "DistMax", 8.0 * MM)
    gmsh.model.mesh.field.setAsBackgroundMesh(f_thr)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.Algorithm", 6)  # Frontal-Delaunay
    gmsh.model.mesh.generate(2)
    gmsh.model.mesh.optimize("Netgen")

    # Quality report (minimum scaled Jacobian / gamma)
    _, elem_tags, _ = gmsh.model.mesh.getElements(2)
    q = gmsh.model.mesh.getElementQualities(elem_tags[0], "gamma")
    node_tags, _, _ = gmsh.model.mesh.getNodes()
    stats = {"nodes": int(len(node_tags)), "triangles": int(len(elem_tags[0])),
             "gamma_min": round(float(q.min()), 3), "gamma_mean": round(float(q.mean()), 3),
             "h_min_mm": h_min, "h_max_mm": h_max}
    gmsh.option.setNumber("Mesh.MshFileVersion", 4.1)
    gmsh.write(str(OUT / "section.msh"))
    gmsh.finalize()
    (OUT / "summary.json").write_text(json.dumps(stats, indent=1))
    print(stats)


if __name__ == "__main__":
    main()
