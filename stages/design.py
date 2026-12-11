"""Single source of truth for the module design.

Every stage imports these numbers, so changing the cell pitch here changes
the CAD, the mesh and the thermal model together.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# Module layout: 4 series groups (columns) x 3 parallel cells (rows) = 4S3P
N_SERIES = 4
N_PARALLEL = 3

CELL_D = 26.0          # mm, 26650 cell
CELL_H = 65.0          # mm
PITCH = 30.0           # mm, cell centre spacing
HOLE_CLEARANCE = 0.2   # mm radial, filled with thermal paste
MARGIN = 8.0           # mm, block wall beyond outer cells
CHANNEL_D = 7.0        # mm, coolant channel bored through the block

BLOCK_W = (N_SERIES - 1) * PITCH + CELL_D + 2 * MARGIN    # x
BLOCK_D = (N_PARALLEL - 1) * PITCH + CELL_D + 2 * MARGIN  # y
BLOCK_H = CELL_H - 10.0                                    # z, cells stand 5 mm proud each side


def cell_centres():
    x0 = -(N_SERIES - 1) * PITCH / 2
    y0 = -(N_PARALLEL - 1) * PITCH / 2
    return [(x0 + i * PITCH, y0 + j * PITCH)
            for i in range(N_SERIES) for j in range(N_PARALLEL)]


def channel_centres():
    """Channels sit at the interstitial points between four cells."""
    x0 = -(N_SERIES - 2) * PITCH / 2
    y0 = -(N_PARALLEL - 2) * PITCH / 2
    return [(x0 + i * PITCH, y0 + j * PITCH)
            for i in range(N_SERIES - 1) for j in range(N_PARALLEL - 1)]


# Thermal properties (SI)
K_AL = 167.0                 # W/m/K, Al 6061-T6
RHO_CP_AL = 2700 * 896       # J/m3/K
K_CELL_RADIAL = 0.6          # W/m/K, jelly-roll radial conductivity
RHO_CP_CELL = 2200 * 1100    # J/m3/K
H_COOLANT = 1500.0           # W/m2/K, water-glycol in 7 mm channel
H_AIR = 10.0                 # W/m2/K, natural convection on outer walls
T_AMBIENT = 25.0             # C
T_COOLANT = 25.0             # C
