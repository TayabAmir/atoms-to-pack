# Atoms to Pack

[![pipeline](https://github.com/TayabAmir/atoms-to-pack/actions/workflows/pipeline.yml/badge.svg)](https://github.com/TayabAmir/atoms-to-pack/actions/workflows/pipeline.yml) [![site](https://img.shields.io/badge/results-live%20site-0f766e)](https://tayabamir.github.io/atoms-to-pack/)

**A battery module designed end to end with nine open-source simulation tools, each stage feeding the next.**

Live results page: **https://tayabamir.github.io/atoms-to-pack/** (rebuilt by CI on every push)

```
 pymatgen + ASE      PyBaMM          CadQuery        Gmsh           FEniCSx         ngspice          Verilator + Yosys
 ┌───────────┐   ┌───────────┐   ┌───────────┐   ┌──────────┐   ┌───────────┐   ┌────────────┐   ┌────────────────┐
 │ 1 cathode │──▶│ 2 cell    │──▶│ 3 module  │──▶│ 4 mesh   │──▶│ 5 thermal │   │ 6 circuit  │──▶│ 7 BMS logic    │
 │ crystal,  │   │ DFN model │   │ CAD, STEP │   │ tagged   │   │ transient │   │ ECM check, │   │ RTL, testbench │
 │ foils EOS │   │ + ECM fit │   │ + STL     │   │ section  │   │ FEM       │   │ balancing  │   │ synthesis      │
 └───────────┘   └─────┬─────┘   └───────────┘   └──────────┘   └─────▲─────┘   └─────▲──────┘   └───────▲────────┘
                       │  heat(t) at 2C ─────────────────────────────┘               │                  │
                       │  R0, R1, C1, OCV(SOC) ───────────────────────────────────────┘                  │
                       └──── voltage trace ── + temperature (stage 5) + balancing voltages (stage 6) ────┘
```

| Stage | Tool | What it does | Output handed on |
|---|---|---|---|
| 1 Materials | **pymatgen**, **ASE** | LiFePO₄ olivine (Pnma) from Wyckoff positions: theoretical capacity, density, simulated XRD. Al/Cu current-collector equation of state (EMT, Birch–Murnaghan fit). | capacity check |
| 2 Cell | **PyBaMM** | DFN + lumped thermal model of an LFP 26650 cell (Prada 2013), discharged at 0.5/1/2C; 2C pulse → Thevenin equivalent-circuit fit. | heat(t), R0/R1/C1, OCV curve |
| 3 CAD | **CadQuery** | Parametric 4S3P module: Al heat-spreader block, cell pockets, 6 coolant channels, bus bars. STEP + STL. | geometry |
| 4 Mesh | **Gmsh** | OCC cross-section, fragmented for a conforming mesh, physical groups per cell, size field near the channels. | `section.msh` |
| 5 Thermal | **FEniCSx** | Transient heat equation, P1/backward Euler, piecewise-constant materials, Robin BCs. Liquid / no flow / aged-cell scenarios. | T(t) |
| 6 Circuit | **ngspice** | ECM vs DFN validation; 4S passive balancing with behavioural OCV sources, coulomb-counting capacitors and hysteretic switches. | balancing voltages |
| 7 BMS logic | **Verilog**, **Verilator**, **Yosys** | Protection + contactor FSM + balancing RTL; C++ testbench replays physics-derived stimulus; Python reference model checks every sample; synthesis to gates and iCE40. | — |

All dimensions and material constants live in [`stages/design.py`](stages/design.py).

## Run it

```bash
make setup        # Python 3.11 venv with pybamm, pymatgen, ase, cadquery, gmsh
make eda-image    # Docker image with ngspice, verilator, yosys
make all          # stages 1-7 (stage 5 runs in the dolfinx/dolfinx Docker image)
make serve        # http://localhost:8000
```

CI ([`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml)) runs the same stages on Ubuntu runners and deploys `site/` to GitHub Pages.

## Modelling assumptions and limits

- **Stage 1:** EMT is a classical potential, so the bulk moduli are rough estimates (EMT gives Al ≈ 37 GPa and Cu ≈ 134 GPa; experiment is ≈ 76 and ≈ 140). The ASE workflow carries over directly to DFT with `ase.calculators.espresso` (Quantum ESPRESSO).
- **Stage 2:** Prada 2013 electrochemistry for one commercial LFP cell. That set has no thermal or current-collector data, so only those missing keys are filled from the Chen 2020 set. Ageing is not modelled (stage 5 approximates an aged cell as 1.6× heat).
- **Stage 5:** a 2D section with no heat loss through the top and bottom, so the temperatures are an upper bound. Contact between cell and block is assumed perfect (paste-filled). The coolant temperature is constant along each channel.
- **Stage 6:** the balancing model ignores self-discharge spread and temperature-dependent OCV.
- **Stage 7:** the ADC is ideal (quantisation only, no noise). The over-temperature ramp is injected, not simulated.

## Layout

```
stages/01_materials … 07_bms_logic/   one run.py per stage (+ rtl/, tb/ for stage 7)
stages/design.py                      shared design parameters
results/<stage>/summary.json          everything the website shows
site/                                 static website (Plotly, three.js)
docker/eda/                           ngspice + Verilator + Yosys image
```
