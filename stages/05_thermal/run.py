"""Stage 5 - Module thermal FEM (FEniCSx / dolfinx).

Transient heat conduction on the Gmsh cross-section:

    rho*cp dT/dt - div(k grad T) = q        in cells and holder
    -k dT/dn = h (T - T_inf)                on channel walls and outer walls

q comes from the PyBaMM 2C discharge (stage 2): the cell heat [W] as a
function of time, divided by cell volume. Material properties are
piecewise constant (DG0) on the Gmsh physical groups. Backward Euler in
time, P1 Lagrange in space, direct LU solve.

Scenarios:
  liquid   - coolant in the channels (h = 1500 W/m2K)
  air      - channels empty / no flow (h = 10 W/m2K)
  hot_cell - liquid cooling, but one cell (index 4, centre column) has
             1.6x the heat (aged cell with higher resistance)

2D assumes no heat loss through the top and bottom faces, which makes
the predicted temperatures conservative (an upper bound).
"""
import json
import sys
from pathlib import Path

import numpy as np
import ufl
from mpi4py import MPI
from petsc4py import PETSc
from dolfinx import fem
from dolfinx.fem.petsc import LinearProblem

try:  # dolfinx >= 0.10
    from dolfinx.io import gmsh as gmshio
except ImportError:  # dolfinx 0.8 / 0.9
    from dolfinx.io import gmshio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import design as d  # noqa: E402

OUT = d.RESULTS / "05_thermal"
OUT.mkdir(parents=True, exist_ok=True)
HOLDER, CELL0, CHANNEL, OUTER = 1, 101, 201, 202
N_CELLS = d.N_SERIES * d.N_PARALLEL
HOT_CELL = 4


def load_mesh():
    data = gmshio.read_from_msh(str(d.RESULTS / "04_mesh" / "section.msh"),
                                MPI.COMM_WORLD, 0, gdim=2)
    if isinstance(data, tuple):
        return data[0], data[1], data[2]
    return data.mesh, data.cell_tags, data.facet_tags


def piecewise(Q, cell_tags, holder_val, cell_vals):
    f = fem.Function(Q)
    f.x.array[cell_tags.find(HOLDER)] = holder_val
    for i in range(N_CELLS):
        f.x.array[cell_tags.find(CELL0 + i)] = cell_vals[i]
    f.x.scatter_forward()
    return f


def run(mesh, ct, ft, heat_t, heat_w, h_channel, heat_factor):
    V = fem.functionspace(mesh, ("Lagrange", 1))
    Q = fem.functionspace(mesh, ("DG", 0))
    cell_area = np.pi * (d.CELL_D / 2 * 1e-3) ** 2
    cell_volume = cell_area * d.CELL_H * 1e-3

    k = piecewise(Q, ct, d.K_AL, [d.K_CELL_RADIAL] * N_CELLS)
    rc = piecewise(Q, ct, d.RHO_CP_AL, [d.RHO_CP_CELL] * N_CELLS)
    q_shape = piecewise(Q, ct, 0.0, heat_factor)  # multiplies W/m3
    q_scale = fem.Constant(mesh, PETSc.ScalarType(0.0))

    ds = ufl.Measure("ds", domain=mesh, subdomain_data=ft)
    dt = fem.Constant(mesh, PETSc.ScalarType(5.0))
    T_n = fem.Function(V)
    T_n.x.array[:] = d.T_AMBIENT
    T, v = ufl.TrialFunction(V), ufl.TestFunction(V)

    a = (rc / dt * T * v + k * ufl.dot(ufl.grad(T), ufl.grad(v))) * ufl.dx \
        + h_channel * T * v * ds(CHANNEL) + d.H_AIR * T * v * ds(OUTER)
    L = (rc / dt * T_n * v + q_scale * q_shape * v) * ufl.dx \
        + h_channel * d.T_COOLANT * v * ds(CHANNEL) + d.H_AIR * d.T_AMBIENT * v * ds(OUTER)
    opts = {"ksp_type": "preonly", "pc_type": "lu"}
    try:
        problem = LinearProblem(a, L, petsc_options=opts,
                                petsc_options_prefix="heat_")
    except TypeError:  # older dolfinx without the prefix argument
        problem = LinearProblem(a, L, petsc_options=opts)

    cell_dofs = [np.unique(V.dofmap.list[ct.find(CELL0 + i)]) for i in range(N_CELLS)]
    times = np.arange(0.0, heat_t[-1] + 1e-9, float(dt.value))
    hist = {"time_s": [], "max_C": [], "cell_mean_C": [], "holder_mean_C": []}
    holder_dofs = np.unique(V.dofmap.list[ct.find(HOLDER)])
    for t in times[1:]:
        q_scale.value = np.interp(t, heat_t, heat_w) / cell_volume
        Th = problem.solve()
        T_n.x.array[:] = Th.x.array
        arr = Th.x.array
        hist["time_s"].append(float(t))
        hist["max_C"].append(round(float(arr.max()), 3))
        hist["cell_mean_C"].append([round(float(arr[c].mean()), 3) for c in cell_dofs])
        hist["holder_mean_C"].append(round(float(arr[holder_dofs].mean()), 3))
    return V, T_n, hist


def steady(mesh, ct, ft, heat_w_mean, h_channel, heat_factor):
    """Continuous duty: back-to-back 2C cycles, heat = cycle-average value."""
    V = fem.functionspace(mesh, ("Lagrange", 1))
    Q = fem.functionspace(mesh, ("DG", 0))
    cell_volume = np.pi * (d.CELL_D / 2 * 1e-3) ** 2 * d.CELL_H * 1e-3
    k = piecewise(Q, ct, d.K_AL, [d.K_CELL_RADIAL] * N_CELLS)
    q = piecewise(Q, ct, 0.0, [f * heat_w_mean / cell_volume for f in heat_factor])
    ds = ufl.Measure("ds", domain=mesh, subdomain_data=ft)
    T, v = ufl.TrialFunction(V), ufl.TestFunction(V)
    a = k * ufl.dot(ufl.grad(T), ufl.grad(v)) * ufl.dx \
        + h_channel * T * v * ds(CHANNEL) + d.H_AIR * T * v * ds(OUTER)
    L = q * v * ufl.dx + h_channel * d.T_COOLANT * v * ds(CHANNEL) \
        + d.H_AIR * d.T_AMBIENT * v * ds(OUTER)
    opts = {"ksp_type": "preonly", "pc_type": "lu"}
    try:
        Th = LinearProblem(a, L, petsc_options=opts, petsc_options_prefix="steady_").solve()
    except TypeError:
        Th = LinearProblem(a, L, petsc_options=opts).solve()
    cell_mean = [float(Th.x.array[np.unique(V.dofmap.list[ct.find(CELL0 + i)])].mean())
                 for i in range(N_CELLS)]
    return V, Th, cell_mean


def field_payload(V, T):
    """Vertex coords, triangle connectivity and nodal temperature for the website."""
    xy = V.tabulate_dof_coordinates()[:, :2] * 1e3
    tri = V.dofmap.list
    return {"xy_mm": np.round(xy, 2).tolist(), "triangles": tri.tolist(),
            "T_C": np.round(T.x.array, 2).tolist()}


def main():
    mesh, ct, ft = load_mesh()
    cell = json.loads((d.RESULTS / "02_cell" / "summary.json").read_text())
    dis = next(c for c in cell["discharge"] if c["c_rate"] == 2.0)
    heat_t, heat_w = np.array(dis["time_s"]), np.array(dis["heat_W"])

    scenarios = {
        "liquid": (d.H_COOLANT, [1.0] * N_CELLS),
        "air": (d.H_AIR, [1.0] * N_CELLS),
        "hot_cell": (d.H_COOLANT, [1.6 if i == HOT_CELL else 1.0 for i in range(N_CELLS)]),
    }
    results = {"load_case": "2C discharge, heat from PyBaMM DFN",
               "duration_s": float(heat_t[-1]), "mean_heat_W": dis["mean_heat_W"],
               "scenarios": {}}
    for name, (h, factor) in scenarios.items():
        V, T, hist = run(mesh, ct, ft, heat_t, heat_w, h, factor)
        final = np.array(hist["cell_mean_C"][-1])
        results["scenarios"][name] = {
            "h_channel": h, "heat_factor": factor,
            "peak_C": max(hist["max_C"]),
            "final_cell_mean_C": final.tolist(),
            "cell_spread_C": round(float(final.max() - final.min()), 3),
            "history": {k: v[::6] for k, v in hist.items()},  # every 30 s
        }
        Vs, Ts, cm = steady(mesh, ct, ft, dis["mean_heat_W"], h, factor)
        results["scenarios"][name]["steady"] = {
            "peak_C": round(float(Ts.x.array.max()), 2),
            "cell_mean_C": [round(c, 2) for c in cm],
            "cell_spread_C": round(max(cm) - min(cm), 2)}
        (OUT / f"field_{name}.json").write_text(json.dumps(field_payload(Vs, Ts)))
        sc = results["scenarios"][name]
        print(f"{name:9s} one discharge: peak {sc['peak_C']:.2f} C | continuous: "
              f"peak {sc['steady']['peak_C']:.2f} C, spread {sc['steady']['cell_spread_C']:.2f} C")
    (OUT / "summary.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
