# ngspice, Verilator, Yosys and a C++ toolchain, plus numpy for the stage scripts
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      verilator yosys ngspice g++ make python3 python3-numpy \
 && rm -rf /var/lib/apt/lists/*
