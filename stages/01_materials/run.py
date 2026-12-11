"""Stage 1 - Materials (pymatgen + ASE).

pymatgen: build the LiFePO4 olivine cathode crystal from its published
Wyckoff positions (Pnma), then derive the numbers a cell designer needs:
theoretical gravimetric capacity, crystal density, and a simulated Cu-Ka
XRD pattern that could be compared with a lab diffractogram.

ASE: the cathode current collector is aluminium foil and the anode
collector is copper foil. We use ASE's EMT potential (valid for Al and Cu)
to fit an equation of state and get each metal's lattice constant and bulk
modulus. These are classical-potential estimates, not DFT; the point is
the workflow (structure -> calculator -> EOS fit), which carries over
unchanged to Quantum ESPRESSO via ase.calculators.espresso.
"""
import json
from pathlib import Path

import numpy as np
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.eos import EquationOfState
from ase.units import GPa
from pymatgen.analysis.diffraction.xrd import XRDCalculator
from pymatgen.core import Composition, Lattice, Structure
from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

OUT = Path(__file__).resolve().parents[2] / "results" / "01_materials"
OUT.mkdir(parents=True, exist_ok=True)
FARADAY = 96485.33212  # C/mol


def theoretical_capacity(formula: str, electrons: float = 1.0) -> float:
    """Gravimetric capacity in mAh/g: n*F / (3.6 * M)."""
    return electrons * FARADAY / (3.6 * Composition(formula).weight)


def build_lfp() -> Structure:
    # Olivine LiFePO4, Pnma (No. 62). Lattice and positions from
    # Streltsov et al., Acta Cryst. B 49 (1993) 147.
    lattice = Lattice.orthorhombic(10.332, 6.010, 4.692)
    species = ["Li", "Fe", "P", "O", "O", "O"]
    coords = [
        [0.0, 0.0, 0.0],        # Li 4a
        [0.2822, 0.25, 0.9747],  # Fe 4c
        [0.0948, 0.25, 0.4182],  # P  4c
        [0.0968, 0.25, 0.7428],  # O1 4c
        [0.4571, 0.25, 0.2060],  # O2 4c
        [0.1656, 0.0465, 0.2848],  # O3 8d
    ]
    return Structure.from_spacegroup("Pnma", lattice, species, coords)


def collector_eos(symbol: str) -> dict:
    a0 = {"Al": 4.05, "Cu": 3.61}[symbol]
    volumes, energies = [], []
    for scale in np.linspace(0.95, 1.05, 11):
        atoms = bulk(symbol, "fcc", a=a0 * scale, cubic=True)
        atoms.calc = EMT()
        volumes.append(atoms.get_volume() / len(atoms))
        energies.append(atoms.get_potential_energy() / len(atoms))
    eos = EquationOfState(volumes, energies, eos="birchmurnaghan")
    v0, e0, b = eos.fit()
    return {
        "symbol": symbol,
        "lattice_constant_A": round((4 * v0) ** (1 / 3), 4),
        "bulk_modulus_GPa": round(b / GPa, 1),
        "volumes_A3": [round(v, 4) for v in volumes],
        "energies_eV": [round(e, 5) for e in energies],
    }


def main():
    lfp = build_lfp()
    sga = SpacegroupAnalyzer(lfp, symprec=0.01)
    xrd = XRDCalculator(wavelength="CuKa").get_pattern(lfp, two_theta_range=(10, 60))
    peaks = sorted(
        zip(xrd.x, xrd.y, [h[0]["hkl"] for h in xrd.hkls]), key=lambda p: -p[1]
    )[:8]

    lfp.to(filename=str(OUT / "LiFePO4.cif"))
    summary = {
        "cathode": {
            "formula": lfp.composition.reduced_formula,
            "space_group": sga.get_space_group_symbol(),
            "atoms_in_cell": len(lfp),
            "density_g_cm3": round(lfp.density, 3),
            "theoretical_capacity_mAh_g": round(theoretical_capacity("LiFePO4"), 1),
            "xrd": {"two_theta": [round(x, 3) for x in xrd.x],
                    "intensity": [round(y, 2) for y in xrd.y]},
            "top_peaks": [{"two_theta": round(x, 2), "intensity": round(y, 1),
                           "hkl": list(h)} for x, y, h in peaks],
        },
        "anode": {
            "formula": "LiC6",
            "theoretical_capacity_mAh_g": round(theoretical_capacity("C6"), 1),
        },
        "collectors": [collector_eos("Al"), collector_eos("Cu")],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    c = summary["cathode"]
    print(f"LiFePO4 {c['space_group']}: {c['density_g_cm3']} g/cm3, "
          f"{c['theoretical_capacity_mAh_g']} mAh/g")
    for m in summary["collectors"]:
        print(f"{m['symbol']}: a0={m['lattice_constant_A']} A, B={m['bulk_modulus_GPa']} GPa")


if __name__ == "__main__":
    main()
