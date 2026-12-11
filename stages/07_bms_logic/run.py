"""Stage 7 - Digital BMS controller (Verilog, Verilator, Yosys).

1. Build a stimulus from upstream physics, one ADC sample per row:
     A  rest with SOC mismatch - cell voltages from the ngspice balancing
        run (stage 6) -> balance enables should switch off as cells converge
     B  start -> precharge -> run
     C  2C discharge - voltage from PyBaMM (stage 2), temperature from the
        FEniCSx liquid-cooled module (stage 5) -> under-voltage trip at end
     D  rest, voltage recovers, fault_clear -> back to IDLE
     E  restart, then an injected over-temperature ramp -> OT trip
2. Verilator compiles the RTL with a C++ testbench and replays it.
3. A Python reference model computes the expected outputs; every sample
   must match the RTL.
4. Yosys synthesises the design (generic gates and Lattice iCE40 FPGA).

Needs `verilator`, `yosys` and a C++ compiler on PATH.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import design as d  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = d.RESULTS / "07_bms_logic"
OUT.mkdir(parents=True, exist_ok=True)
P = dict(OV=2920, UV=2000, OT=760, BAL_DELTA=4, BAL_MIN=2560, DEB=4, PRE=8)
OFFSETS_MV = np.array([6.0, 2.0, -1.0, -4.0])  # cell-to-cell spread under load


def vcode(v):
    return np.clip(np.round(np.asarray(v) / 0.00125), 0, 4095).astype(int)


def tcode(t):
    return np.clip(np.round((np.asarray(t) + 40) * 8), 0, 4095).astype(int)


def build_stimulus():
    cell = json.loads((d.RESULTS / "02_cell" / "summary.json").read_text())
    bal = json.loads((d.RESULTS / "06_circuit" / "summary.json").read_text())["balancing"]
    th = json.loads((d.RESULTS / "05_thermal" / "summary.json").read_text())
    soc_grid, ocv = cell["ocv_curve"]["soc"], cell["ocv_curve"]["voltage_V"]
    rows, phase = [], []

    def add(v4, t, start=0, clear=0, tag=""):
        rows.append([*vcode(v4), int(tcode(t)), start, clear])
        phase.append(tag)

    # A: balancing rest, sample the ngspice SOC trajectories
    soc = np.array(bal["soc"])
    for k in np.linspace(0, soc.shape[1] - 1, 40).astype(int):
        add([np.interp(s, soc_grid, ocv) for s in soc[:, k]], 25.0, tag="A rest/balance")
    v_rest = [np.interp(s, soc_grid, ocv) for s in soc[:, -1]]
    # B: start, precharge
    add(v_rest, 25.0, start=1, tag="B start")
    for _ in range(11):
        add(v_rest, 25.0, tag="B precharge")
    # C: 2C discharge
    dis = next(c for c in cell["discharge"] if c["c_rate"] == 2.0)
    hist = th["scenarios"]["liquid"]["history"]
    # start where the 2C curve has removed as much charge as the balanced pack
    # has already lost, so the voltage continues smoothly from phase A
    q_used = (1 - soc[:, -1].mean()) * cell["cell"]["nominal_capacity_Ah"]
    t_start = float(np.interp(q_used, dis["capacity_Ah"], dis["time_s"]))
    for t in np.linspace(t_start, dis["time_s"][-1], 80):
        v = np.interp(t, dis["time_s"], dis["voltage_V"])
        temp = np.interp(t, hist["time_s"], hist["max_C"], left=25.0)
        add(v + OFFSETS_MV / 1000 * (1 + 3 * t / dis["time_s"][-1]), temp, tag="C 2C discharge")
    # D: rest - voltage relaxes to OCV near empty, clear the fault
    v_low = np.interp(0.05, soc_grid, ocv)
    for k in range(12):
        add([v_low] * 4, 30.0, clear=int(k == 8), tag="D recover")
    # E: restart and injected over-temperature ramp
    add([v_low + 0.15] * 4, 30.0, start=1, tag="E start")
    for temp in np.linspace(30, 62, 30):
        add([v_low + 0.15] * 4, temp, tag="E OT injection")
    arr = np.array(rows, dtype=int)
    np.savetxt(OUT / "stimulus.csv", arr, fmt="%d", delimiter=",",
               header="v1,v2,v3,v4,temp,start,fault_clear", comments="")
    return arr, phase


def reference_model(stim):
    """Cycle-accurate Python model of rtl/bms_ctrl.v (one step per sample)."""
    st, pre, cnt, flt, bal = 0, 0, [0, 0, 0], [0, 0, 0], 0
    out = []
    for v1, v2, v3, v4, temp, start, clear in stim:
        v = [v1, v2, v3, v4]
        vmin, vmax = min(v), max(v)
        now = [vmax > P["OV"], vmin < P["UV"], temp > P["OT"]]
        any_f, healthy = any(flt), not any(now)
        n_cnt = [min(c + 1, P["DEB"]) if n else 0 for c, n in zip(cnt, now)]
        n_flt = [1 if (n and c == P["DEB"] - 1) else f for c, n, f in zip(cnt, now, flt)]
        n_st, n_pre = st, pre
        if st == 0:
            if any_f: n_st = 3
            elif start: n_st, n_pre = 1, 0
        elif st == 1:
            if any_f: n_st = 3
            elif pre == P["PRE"] - 1: n_st = 2
            else: n_pre = pre + 1
        elif st == 2:
            if any_f: n_st = 3
        elif st == 3 and clear and healthy:
            n_st, n_flt, n_cnt = 0, [0, 0, 0], [0, 0, 0]
        bal = sum(1 << i for i in range(4)
                  if st != 3 and not any_f and v[i] > vmin + P["BAL_DELTA"]
                  and v[i] > P["BAL_MIN"])
        st, pre, cnt, flt = n_st, n_pre, n_cnt, n_flt
        out.append([st, int(st in (1, 2)), int(st == 1), bal, *flt])
    return np.array(out, dtype=int)


def sh(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"command failed: {cmd}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def main():
    stim, phase = build_stimulus()
    build = OUT / "obj_dir"
    sh(f"verilator --cc --exe --build --trace -Wall -Wno-UNUSEDPARAM "
       f"--Mdir {build} {HERE / 'rtl/bms_ctrl.v'} {HERE / 'tb/tb_bms.cpp'} -o Vtb", OUT)
    print(sh(f"{build / 'Vtb'}", OUT).strip())
    rtl = np.loadtxt(OUT / "response.csv", delimiter=",", skiprows=1, dtype=int)
    ref = reference_model(stim)
    mismatches = int(np.any(rtl != ref, axis=1).sum())
    print(f"RTL vs reference model: {mismatches} mismatching samples of {len(ref)}")

    ys = sh(f"yosys -q -p 'read_verilog {HERE / 'rtl/bms_ctrl.v'}; "
            f"synth -top bms_ctrl; tee -o generic.txt stat; "
            f"design -reset; read_verilog {HERE / 'rtl/bms_ctrl.v'}; "
            f"synth_ice40 -top bms_ctrl; tee -o ice40.txt stat'", OUT)
    del ys

    def cells(txt):
        m = re.search(r"Number of cells:\s+(\d+)", txt) or re.search(r"(\d+)\s+cells", txt)
        types = dict((k, int(v)) for v, k in re.findall(r"^\s+(\d+)\s+(\$?\S+)\s*$", txt, re.M)
                     if not k.endswith(":")) or \
            dict((k, int(v)) for k, v in re.findall(r"^\s+(\$?[\w$]+)\s+(\d+)\s*$", txt, re.M))
        return int(m.group(1)), types
    gen_n, gen_types = cells((OUT / "generic.txt").read_text())
    ice_n, ice_types = cells((OUT / "ice40.txt").read_text())
    lut = sum(v for k, v in ice_types.items() if "LUT" in k)
    ff = sum(v for k, v in ice_types.items() if "DFF" in k)
    print(f"Yosys: {gen_n} generic cells; iCE40 {lut} LUT4 + {ff} DFF")

    names = ["state", "contactor", "precharge", "bal_en", "ov_fault", "uv_fault", "ot_fault"]
    summary = {
        "samples": len(stim), "mismatches": mismatches, "params": P,
        "phase": phase,
        "stimulus": {"v_mV": (stim[:, :4] * 1.25).round(2).T.tolist(),
                     "temp_C": (stim[:, 4] / 8 - 40).round(2).tolist(),
                     "start": stim[:, 5].tolist(), "fault_clear": stim[:, 6].tolist()},
        "response": {n: rtl[:, i].tolist() for i, n in enumerate(names)},
        "synthesis": {"generic_cells": gen_n, "generic_types": gen_types,
                      "ice40_cells": ice_n, "ice40_lut4": lut, "ice40_dff": ff,
                      "ice40_types": ice_types},
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    if mismatches:
        sys.exit("RTL does not match reference model")


if __name__ == "__main__":
    main()
