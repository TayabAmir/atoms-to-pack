"""Copy pipeline results into site/data and write site/index.html.

index.html is generated from index.template.html with a content hash in
every asset URL (style.css?v=<hash>, data/x.json?v=<hash>), so browsers
never mix a cached old script with a new page after a redeploy.
"""
import hashlib
import json
import shutil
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
(DATA / "meta.json").write_text(json.dumps({
    "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}))

SITE = ROOT / "site"
h = hashlib.sha256()
for f in sorted([SITE / "app.js", SITE / "viewer.js", SITE / "style.css",
                 SITE / "index.template.html", *DATA.glob("*")]):
    if f.name != "meta.json":
        h.update(f.read_bytes())
build = h.hexdigest()[:10]
html = (SITE / "index.template.html").read_text().replace("__BUILD__", build)
(SITE / "index.html").write_text(html)
print(f"site/data: {len(COPY) + 1} files, build {build}")
