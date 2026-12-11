# Study guide: know this project well enough to defend it

Before you talk about this project, read each stage's `run.py` alongside this guide. Run `make all` yourself, then change one number in `stages/design.py` and watch what moves. Interviewers will ask *why*, not *what*.

**The one-sentence pitch:** "I chained nine open-source simulation tools into one reproducible battery-module design pipeline. The heat from the electrochemical model drives the FEM, the fitted circuit drives the SPICE model, and both feed the stimulus for the Verilog BMS. CI reruns all of it and redeploys the results site."

---

## 1 · Materials: pymatgen + ASE

**What it does:** builds LiFePO₄ from space group Pnma plus Wyckoff positions (`Structure.from_spacegroup`), then computes theoretical capacity, density and XRD. Fits an equation of state for Al and Cu foils with the EMT potential.

**Key numbers:** 169.9 mAh/g, 3.60 g/cm³. Al EOS gives a₀ = 3.99 Å and B = 37 GPa (experiment: 4.05 Å, 76 GPa).

**Likely questions**
- *How is theoretical capacity computed?* Q = n·F / (3.6·M). n = 1 Li per formula unit, F = 96485 C/mol, M = 157.76 g/mol. The 3.6 converts C/g to mAh/g.
- *Why is the bulk modulus off by 2×?* EMT is a simple embedded-atom-style potential fitted for structure, not elastic constants. For real numbers you swap `EMT()` for `Espresso(...)` (Quantum ESPRESSO DFT). The ASE EOS workflow stays identical, and that portability is the reason to use ASE.
- *What does the XRD tell you?* Peak positions come from the lattice (Bragg's law) and intensities from the atom positions (structure factor). Comparing with a measured pattern checks phase purity. The strongest LFP peaks are (311), (111) and (020).
- *Why Birch–Murnaghan?* It's an EOS form whose fit parameters are V₀, E₀, B and B′. The minimum gives the equilibrium volume, and the curvature gives the bulk modulus.

## 2 · Cell: PyBaMM

**What it does:** runs the Doyle–Fuller–Newman (DFN) model with a lumped thermal model on Prada 2013 LFP parameters. Then a 2C pulse, and a fit of a Thevenin equivalent circuit (R0 + R1‖C1).

**Key numbers:** 1.60 Ah delivered at 2C (versus 2.12 Ah at 0.5C), about 0.96 W average heat per cell at 2C. R0 = 23 mΩ, R1 = 4.9 mΩ, τ = 23 s, fit RMS error 1.4 mV.

**Likely questions**
- *DFN vs SPM vs ECM?* The DFN solves lithium diffusion in the particles (pseudo-2D) plus electrolyte transport and potentials, so it's the most physical and the slowest. SPM treats each electrode as a single particle and drops the electrolyte dynamics. An ECM is just R and C elements: fast enough for a BMS, but only valid near where it was fitted.
- *Why does capacity drop at higher C-rate?* Concentration polarisation and ohmic drop make the cell hit the 2.0 V cutoff earlier. Diffusion in the solid limits how fast lithium can leave the particle surfaces.
- *Where does the heat come from?* Ohmic heating (I²R in the electrolyte and solid), irreversible reaction heat (overpotential × current), reversible entropic heat (T·dU/dT), and heat of mixing.
- *Why fit over the pulse AND the relaxation?* With only a 30 s pulse, τ is poorly constrained: the first fit gave τ = 98 s and a 6 mV error. The relaxation curve pins it down. Also be ready to explain the duplicate-timestamp bug I found while debugging; it's a good story about validating against an independent tool.
- *Parameter caveat:* Prada 2013 has no thermal data, so only the missing keys were filled from Chen 2020. Say this up front. It shows you know your inputs.

## 3 · CAD: CadQuery

**What it does:** builds the block with `box`, then pockets and channels with `pushPoints().circle().extrude()` and `cut`. Cells and bus bars are separate solids, combined with `Assembly` into a STEP file, plus STL files for the web.

**Likely questions**
- *Why code-CAD instead of SolidWorks?* It's parametric, diffable in git, scriptable in CI, and the same `design.py` drives the mesh and the FEM, so the geometry can't drift between tools.
- *STEP vs STL?* STEP is exact B-rep geometry (NURBS, topology), the format for CAD exchange and meshing. STL is a triangle soup for display and 3D printing.
- *Design choices:* the 30 mm pitch leaves 3.6 mm of aluminium between pockets (26.4 mm bores with paste clearance). The 7 mm channels sit at the interstitial points, 15√2 ≈ 21.2 mm from each cell centre, which leaves about 4.5 mm of wall between channel and cell.

## 4 · Mesh: Gmsh

**What it does:** OCC rectangle minus channel disks, then a `fragment` with the cell disks gives conforming interfaces. Physical groups mark each cell, the holder, the channels and the outer walls. A `Distance` → `Threshold` size field refines the mesh near the channels, followed by Netgen optimisation.

**Key numbers:** 11,472 triangles; minimum γ 0.61, mean γ 0.97.

**Likely questions**
- *Why fragment?* Without it, the cell and holder meshes don't share nodes at the interface, and heat can't flow between them in a standard continuous-Galerkin FEM.
- *What is γ?* Gmsh's element-quality measure (inradius over circumradius, normalised): 1 for an equilateral triangle, toward 0 for slivers. Slivers hurt conditioning and accuracy.
- *Why refine near the channels?* The steepest temperature gradients are in the thin metal between cell and coolant.
- *How would you check the mesh is fine enough?* A convergence study: halve h_max and check that the peak temperature changes by less than about 0.1 °C. (This is a good "next step" to mention, or to do yourself before the interview.)

## 5 · Thermal: FEniCSx (dolfinx)

**What it does:** solves the weak form of ρc∂T/∂t − ∇·(k∇T) = q with Robin BCs. k, ρc and q are DG0 fields set from the Gmsh cell tags. Backward Euler with dt = 5 s, P1 elements, LU solver. Three scenarios, each solved both transiently and at steady state.

**Key numbers:** continuous 2C cycling reaches 28 °C with liquid cooling and 57 °C without. A single discharge stays under 34 °C in every case.

**Likely questions**
- *Write the weak form:* ∫ρc(Tⁿ⁺¹−Tⁿ)/Δt·v dx + ∫k∇T·∇v dx + ∫h·T·v ds = ∫q·v dx + ∫h·T∞·v ds.
- *Why does the no-coolant case only reach 34 °C in one discharge?* Thermal mass. The block (≈1 kg Al, ≈ 890 J/K) plus the cells (≈ 1000 J/K) together hold ≈ 1.9 kJ/K. One 2C discharge releases about 12 × 0.96 W × 1250 s ≈ 14 kJ, so ≈ 7–8 K of average rise. Steady state is where convection has to remove everything. This insight is the most interesting result; lead with it.
- *Why backward Euler?* It's unconditionally stable for diffusion, so you can take large steps. It's only first-order accurate, but dt = 5 s is small compared with the ~100 s thermal time constants.
- *Why is 2D conservative?* No heat leaves through the top and bottom faces.
- *Why is the cell's k so low (0.6 W/mK)?* Radial conduction crosses many layers of electrode, separator and electrolyte in series. Axial k is about 30 W/mK, which is why real designs often cool from the bottom.

## 6 · Circuit: ngspice

**What it does:** writes the fitted ECM as a netlist and checks it against PyBaMM (1.39 mV RMS, identical to the Python fit, an independent cross-check). The balancing deck models each cell group as: B-source `V = pwl(v(soc), OCV table)` + R0; SOC as a capacitor C = Q (1 V = 100%) fed by `F` (a CCCS) sensing the cell current; and a 10 Ω bleed resistor behind a hysteretic switch.

**Likely questions**
- *Why a capacitor for SOC?* ∫I dt / Q is exactly what a capacitor's voltage does: coulomb counting implemented in circuit primitives.
- *Why `uic`?* It skips the DC operating point, so the capacitor starts at its initial condition instead of its DC steady state.
- *Passive vs active balancing?* Passive bleeds the high cells into resistors as heat: cheap, slow, wasteful. Active moves charge between cells with inductors or capacitors.
- *Why is balancing hard with LFP?* The OCV curve is very flat between about 20% and 90% SOC, so voltage barely reveals SOC differences. That's why this model switches on SOC, not voltage.

## 7 · BMS logic: Verilog + Verilator + Yosys

**What it does:** RTL with min/max over the cells, debounced OV/UV/OT faults (latched), an IDLE→PRECHARGE→RUN→FAULT state machine, and balance enables. A Verilator C++ testbench replays 175 samples built from the earlier stages. A cycle-accurate Python model checks every output (0 mismatches). It's lint-clean under `verilator -Wall`. Yosys reports 316 LUT4 + 26 FF on iCE40.

**Likely questions**
- *Why debounce?* A load step or ADC noise can briefly cross a threshold, and tripping the contactor on one sample is a nuisance trip.
- *Why precharge?* Closing the main contactor straight onto a discharged inverter DC-link capacitor causes a huge inrush current. A precharge resistor charges it first.
- *Where did the 26 flip-flops come from?* state (2) + bal_en (4) + 3 faults + 3×3 debounce counters + 8-bit precharge counter = 26. Being able to account for every register is a strong signal.
- *What were the lint fixes?* Comparisons between 12-bit signals and 32-bit integer parameters. I made sized localparams, plus a 13-bit threshold so `vmin + delta` can't overflow.
- *Reference model vs assertions?* The reference model is scoreboarding. Next steps would be SystemVerilog assertions and formal verification with SymbiYosys (for example, proving the contactor is never closed while any fault is latched).

---

## Things to be honest about

- This is a design-study pipeline, not a validated product. Each stage lists its assumptions in the README.
- The EMT moduli and the 2D thermal model are deliberate simplifications. Be ready to say what you'd use instead (DFT with QE, a 3D model with axial conductivity, CFD for the coolant h).
- Tools on the form that this project does **not** use: OpenFOAM, SU2, CalculiX, Elmer, OpenSCAD, LAMMPS, Quantum ESPRESSO, Xyce, KiCad. Only tick those if you've used them elsewhere. Natural extensions: CalculiX for thermal stress in the block, OpenFOAM for the coolant-channel h, Quantum ESPRESSO behind the same ASE code, KiCad for the balancing board.
