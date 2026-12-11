# Runs the pipeline. Python stages use the local venv; FEniCSx and the EDA
# tools run in Docker so nothing needs compiling on the host.
PY      ?= .venv/bin/python
DOCKER  ?= docker run --rm -v "$(CURDIR)":/work -w /work
DOLFINX ?= dolfinx/dolfinx:v0.12.0
EDA     ?= atp-eda

.PHONY: all setup eda-image materials cell cad mesh thermal circuit logic site serve clean

all: materials cell cad mesh thermal circuit logic

setup:
	uv venv -p 3.11 .venv && uv pip install -p $(PY) -r requirements.txt

eda-image:
	docker build -t $(EDA) docker/eda

materials: ; $(PY) stages/01_materials/run.py
cell:      ; $(PY) stages/02_cell/run.py
cad:       ; $(PY) stages/03_cad/run.py
mesh:      ; $(PY) stages/04_mesh/run.py
thermal:   ; $(DOCKER) $(DOLFINX) python3 stages/05_thermal/run.py
circuit:   ; $(DOCKER) $(EDA) python3 stages/06_circuit/run.py
logic:     ; $(DOCKER) $(EDA) python3 stages/07_bms_logic/run.py

site:
	$(PY) scripts/build_site.py
serve: site
	cd site && python3 -m http.server 8000

clean:
	rm -rf results site/data
