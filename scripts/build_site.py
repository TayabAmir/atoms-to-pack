"""Copy pipeline results into site/data so the static page can load them."""
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R, DATA = ROOT / "results", ROOT / "site" / "data"
DATA.mkdir(parents=True, exist_ok=True)

COPY = {
    "01_materials/summary.json": "materials.json",
    "02_cell/summary.json": "cell.json",
    "03_cad/summary.json": "cad.json",
    "03_cad/block.stl": "block.stl",
    "03_cad/cells.stl": "cells.stl",
    "03_cad/busbars.stl": "busbars.stl",
    "04_mesh/summary.json": "mesh.json",
    "05_thermal/summary.json": "thermal.json",
    "05_thermal/field_liquid.json": "field_liquid.json",
    "05_thermal/field_air.json": "field_air.json",
    "05_thermal/field_hot_cell.json": "field_hot_cell.json",
    "06_circuit/summary.json": "circuit.json",
    "07_bms_logic/summary.json": "bms.json",
}
missing = [s for s in COPY if not (R / s).exists()]
if missing:
    sys.exit(f"missing results: {missing} - run `make all` first")
for src, dst in COPY.items():
    shutil.copy(R / src, DATA / dst)
try:
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout.strip()
except Exception:
    commit = "local"
(DATA / "meta.json").write_text(json.dumps({
    "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "commit": commit}))
print(f"site/data: {len(COPY) + 1} files")
