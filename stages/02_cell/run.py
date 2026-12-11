"""Stage 2 - Cell electrochemistry (PyBaMM).

Doyle-Fuller-Newman (DFN) model of an LFP/graphite 26650 cell
(Prada et al. 2013 parameter set, A123 ANR26650, 2.3 Ah) with a lumped
thermal model.

1. Constant-current discharges at 0.5C / 1C / 2C -> voltage curves,
   temperature rise and heat generation. The 2C heat is the load case
   for the module thermal FEM in stage 5.
2. A pulse test at 50 % SOC -> fit a first-order Thevenin equivalent
   circuit (R0 + R1||C1). Stage 6 runs that circuit in ngspice and checks
   it against PyBaMM.
"""
import json
from pathlib import Path

import numpy as np
import pybamm
from scipy.optimize import curve_fit

OUT = Path(__file__).resolve().parents[2] / "results" / "02_cell"
OUT.mkdir(parents=True, exist_ok=True)


def lfp_params():
    """Prada2013 (LFP) electrochemistry. That set has no thermal or
    current-collector data, so only the keys it lacks are filled from Chen2020
    (current-collector thickness, densities, heat capacities, conductivities,
    surface heat-transfer coefficient). Nothing in Prada2013 is overridden."""
    params = pybamm.ParameterValues("Prada2013")
    chen = pybamm.ParameterValues("Chen2020")
    missing = {k: v for k, v in chen.items() if k not in params.keys()}
    params.update(missing)
    return params


def make_sim(experiment):
    model = pybamm.lithium_ion.DFN(options={"thermal": "lumped", "heat of mixing": "true"})
    params = lfp_params()
    return pybamm.Simulation(model, parameter_values=params, experiment=experiment,
                             solver=pybamm.IDAKLUSolver()), params


def var(sol, *names):
    for n in names:
        try:
            return sol[n].entries
        except KeyError:
            continue
    raise KeyError(names)


def downsample(*arrays, n=300):
    idx = np.unique(np.linspace(0, len(arrays[0]) - 1, n).astype(int))
    return [np.round(a[idx], 5).tolist() for a in arrays]


def discharge_curves(capacity_ah):
    curves = []
    for c_rate in (0.5, 1.0, 2.0):
        sim, params = make_sim(pybamm.Experiment(
            [f"Discharge at {c_rate}C until 2.0 V"]))
        sol = sim.solve()
        t = var(sol, "Time [s]")
        v = var(sol, "Voltage [V]")
        q = var(sol, "Discharge capacity [A.h]")
        temp = var(sol, "Volume-averaged cell temperature [K]",
                   "X-averaged cell temperature [K]") - 273.15
        heat = var(sol, "Total heating [W]")
        t_s, v_s, q_s, temp_s, heat_s = downsample(t, v, q, temp, heat)
        curves.append({
            "c_rate": c_rate,
            "current_A": round(c_rate * capacity_ah, 3),
            "time_s": t_s, "voltage_V": v_s, "capacity_Ah": q_s,
            "temperature_C": temp_s, "heat_W": heat_s,
            "delivered_Ah": round(float(q[-1]), 3),
            "energy_Wh": round(float(np.trapezoid(v * c_rate * capacity_ah, t) / 3600), 3),
            "mean_heat_W": round(float(np.trapezoid(heat, t) / (t[-1] - t[0])), 4),
            "peak_temperature_C": round(float(temp.max()), 2),
        })
        print(f"{c_rate}C: {q[-1]:.3f} Ah, mean heat {curves[-1]['mean_heat_W']} W, "
              f"Tmax {temp.max():.1f} C")
    return curves


def pulse_and_fit(capacity_ah):
    pulse_c = 2.0
    sim, _ = make_sim(pybamm.Experiment([(  # one cycle with four steps
        "Discharge at 1C for 30 minutes",           # go to ~50 % SOC
        "Rest for 1 hour (10 second period)",
        f"Discharge at {pulse_c}C for 30 seconds (0.1 second period)",
        "Rest for 5 minutes (0.5 second period)",
    )]))
    sol = sim.solve()
    pulse, rest = sol.cycles[0].steps[2], sol.cycles[0].steps[3]
    v_ocv = float(sol.cycles[0].steps[1]["Voltage [V]"].entries[-1])
    i_pulse = pulse_c * capacity_ah

    t0 = pulse["Time [s]"].entries[0]
    tp = pulse["Time [s]"].entries - t0
    tr = rest["Time [s]"].entries[1:] - t0  # first rest sample repeats t_pulse
    t_pulse = tp[-1]
    t_all = np.concatenate([tp, tr])
    v_all = np.concatenate([pulse["Voltage [V]"].entries, rest["Voltage [V]"].entries[1:]])

    # Thevenin response to a current step of length t_pulse, fitted over the
    # pulse AND the relaxation so the time constant is well constrained:
    #   on : V = OCV - I*R0 - I*R1*(1 - exp(-t/tau))
    #   off: V = OCV - I*R1*(1 - exp(-t_pulse/tau)) * exp(-(t - t_pulse)/tau)
    def thevenin(t, r0, r1, tau):
        on = t <= t_pulse
        v_on = ocv_v - i_pulse * (r0 + r1 * (1 - np.exp(-t / tau)))
        v_off = ocv_v - i_pulse * r1 * (1 - np.exp(-t_pulse / tau)) * np.exp(-(t - t_pulse) / tau)
        return np.where(on, v_on, v_off)
    ocv_v = v_ocv
    (r0, r1, tau), _ = curve_fit(thevenin, t_all, v_all, p0=[0.02, 0.01, 20.0],
                                 bounds=([0, 0, 0.1], [1, 1, 1000]))
    rmse = float(np.sqrt(np.mean((thevenin(t_all, r0, r1, tau) - v_all) ** 2)))

    i_all = np.where(t_all <= t_pulse, i_pulse, 0.0)
    np.savetxt(OUT / "pulse_pybamm.csv", np.column_stack([t_all, i_all, v_all]),
               delimiter=",", header="time_s,current_A,voltage_V", comments="")
    ecm = {"ocv_V": round(v_ocv, 5), "R0_ohm": round(r0, 6), "R1_ohm": round(r1, 6),
           "C1_F": round(tau / r1, 2), "tau_s": round(tau, 3),
           "pulse_current_A": i_pulse, "fit_rmse_mV": round(rmse * 1e3, 3)}
    print("ECM fit:", ecm)
    return ecm


def ocv_curve(capacity_ah, n=41):
    """Pseudo-OCV from a C/25 discharge (overpotential < ~10 mV)."""
    sim, _ = make_sim(pybamm.Experiment(["Discharge at C/25 until 2.0 V"]))
    sol = sim.solve()
    q = var(sol, "Discharge capacity [A.h]")
    v = var(sol, "Voltage [V]")
    soc = 1 - q / q[-1]
    grid = np.linspace(0, 1, n)
    order = np.argsort(soc)
    return {"soc": grid.round(4).tolist(),
            "voltage_V": np.interp(grid, soc[order], v[order]).round(5).tolist()}


def main():
    params = lfp_params()
    capacity = float(params["Nominal cell capacity [A.h]"])
    geometry = {
        "format": "26650",
        "diameter_mm": 26.0,
        "height_mm": 65.0,
        "nominal_capacity_Ah": capacity,
        "cell_volume_m3": round(np.pi * 0.013 ** 2 * 0.065, 8),
    }
    summary = {"cell": geometry, "discharge": discharge_curves(capacity),
               "ecm": pulse_and_fit(capacity), "ocv_curve": ocv_curve(capacity)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
