"""Stage 6 - Circuit simulation (ngspice).

A) ECM validation: the R0 + R1||C1 Thevenin model fitted in stage 2 is
   written as a SPICE netlist, driven with the same 2C pulse, and its
   terminal voltage is compared with the PyBaMM DFN response.

B) Passive balancing of the 4S string: each cell is an OCV(SOC) behavioural
   source (OCV table from PyBaMM), a series R0, and a coulomb-counting
   SOC capacitor fed by a current-controlled current source. A 10 ohm bleed
   resistor and a hysteretic switch across each cell turns on while that cell's
   SOC is more than 0.5 % above the lowest cell. We simulate 2 hours.

Run with:  python run.py   (needs `ngspice` on PATH)
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import design as d  # noqa: E402

OUT = d.RESULTS / "06_circuit"
OUT.mkdir(parents=True, exist_ok=True)


def ngspice(deck: str, name: str) -> np.ndarray:
    cir = OUT / f"{name}.cir"
    cir.write_text(deck)
    subprocess.run(["ngspice", "-b", cir.name], cwd=OUT, check=True,
                   capture_output=True, text=True)
    return np.loadtxt(OUT / f"{name}.dat")


def ecm_validation(cell):
    e = cell["ecm"]
    ref = np.loadtxt(d.RESULTS / "02_cell" / "pulse_pybamm.csv", delimiter=",", skiprows=1)
    t_end_pulse = ref[ref[:, 1] > 0, 0].max()
    i = e["pulse_current_A"]
    pwl = f"0 {i} {t_end_pulse:.3f} {i} {t_end_pulse + 1e-3:.3f} 0 {ref[-1, 0]:.1f} 0"
    deck = f"""* Thevenin ECM fitted to PyBaMM DFN (stage 2)
Vocv p0 0 DC {e['ocv_V']}
R0 p0 p1 {e['R0_ohm']}
R1 p1 p2 {e['R1_ohm']}
C1 p1 p2 {e['C1_F']}
Iload p2 0 PWL({pwl})
.tran 0.1 {ref[-1, 0]:.1f} 0 0.1 uic
.control
run
wrdata ecm.dat v(p2)
quit
.endc
.end
"""
    sim = ngspice(deck, "ecm")
    v_spice = np.interp(ref[:, 0], sim[:, 0], sim[:, 1])
    rmse = float(np.sqrt(np.mean((v_spice - ref[:, 2]) ** 2)))
    idx = np.unique(np.linspace(0, len(ref) - 1, 400).astype(int))
    print(f"ECM vs DFN RMSE: {rmse * 1e3:.2f} mV")
    return {"time_s": ref[idx, 0].round(2).tolist(),
            "pybamm_V": ref[idx, 2].round(5).tolist(),
            "ngspice_V": v_spice[idx].round(5).tolist(),
            "rmse_mV": round(rmse * 1e3, 3)}


def balancing(cell, soc0=(0.82, 0.78, 0.75, 0.73), r_bal=10.0, t_end=7200):
    soc, ocv = cell["ocv_curve"]["soc"], cell["ocv_curve"]["voltage_V"]
    table = ", ".join(f"{s:.4f}, {v:.4f}" for s, v in zip(soc, ocv))
    q = cell["cell"]["nominal_capacity_Ah"] * 3600 * d.N_PARALLEL  # parallel group
    r0 = cell["ecm"]["R0_ohm"] / d.N_PARALLEL
    smin = "min(min(v(s1),v(s2)),min(v(s3),v(s4)))"
    lines = ["* 4S passive balancing, each 'cell' is one 3P parallel group",
             ".model swbal sw vt=0.004 vh=0.001 ron=0.05 roff=1e8"]
    for k in range(1, 5):
        lo = "0" if k == 1 else f"n{k - 1}"
        lines += [
            f"Bocv{k} a{k} {lo} V = pwl(v(s{k}), {table})",
            f"Vsen{k} a{k} b{k} 0",
            f"R0_{k} b{k} n{k} {r0:.6f}",
            f"Rbal{k} n{k} x{k} {r_bal}",
            f"S{k} x{k} {lo} c{k} 0 swbal",
            f"Bc{k} c{k} 0 V = v(s{k}) - {smin}",
            f"Cs{k} s{k} 0 {q:.1f}",           # 1 V across Cs == 100 % SOC
            f"Fdis{k} s{k} 0 Vsen{k} 1",       # coulomb counter
            f"Rleak{k} s{k} 0 1e12",
        ]
    ics = " ".join(f"v(s{k})={s}" for k, s in enumerate(soc0, 1))
    probes = " ".join(f"v(s{k})" for k in range(1, 5)) + " " + \
        " ".join(f"i(Vsen{k})" for k in range(1, 5))
    lines += [f".ic {ics}", f".tran 5 {t_end} 0 5 uic", ".control", "run",
              f"wrdata bal.dat {probes}", "quit", ".endc", ".end"]
    sim = ngspice("\n".join(lines) + "\n", "bal")
    t = sim[:, 0]
    socs = sim[:, 1::2][:, :4]   # wrdata repeats the time column per vector
    cur = sim[:, 1::2][:, 4:8]
    idx = np.unique(np.linspace(0, len(t) - 1, 300).astype(int))
    spread0, spread1 = np.ptp(socs[0]), np.ptp(socs[-1])
    print(f"Balancing: SOC spread {spread0 * 100:.2f}% -> {spread1 * 100:.2f}% "
          f"in {t_end / 3600:.1f} h")
    return {"time_s": t[idx].round(1).tolist(),
            "soc": socs[idx].T.round(5).tolist(),
            "bleed_A": cur[idx].T.round(4).tolist(),
            "r_bal_ohm": r_bal, "soc_initial": list(soc0),
            "spread_initial_pct": round(spread0 * 100, 3),
            "spread_final_pct": round(spread1 * 100, 3)}


def main():
    cell = json.loads((d.RESULTS / "02_cell" / "summary.json").read_text())
    out = {"ecm_validation": ecm_validation(cell), "balancing": balancing(cell)}
    (OUT / "summary.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
