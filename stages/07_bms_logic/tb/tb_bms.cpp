// Verilator testbench: replays stimulus.csv one ADC sample per row and logs
// the controller's outputs to response.csv; also dumps a VCD waveform.
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "Vbms_ctrl.h"
#include "verilated.h"
#include "verilated_vcd_c.h"

static vluint64_t sim_time = 0;

static void tick(Vbms_ctrl* dut, VerilatedVcdC* vcd) {
    dut->clk = 0; dut->eval(); vcd->dump(sim_time++);
    dut->clk = 1; dut->eval(); vcd->dump(sim_time++);
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    Verilated::traceEverOn(true);
    auto* dut = new Vbms_ctrl;
    auto* vcd = new VerilatedVcdC;
    dut->trace(vcd, 99);
    vcd->open("wave.vcd");

    std::ifstream in("stimulus.csv");
    std::ofstream out("response.csv");
    out << "state,contactor,precharge,bal_en,ov_fault,uv_fault,ot_fault\n";
    std::string line;
    std::getline(in, line);  // header

    dut->rst_n = 0; dut->sample_valid = 0;
    tick(dut, vcd); tick(dut, vcd);
    dut->rst_n = 1;

    int rows = 0;
    while (std::getline(in, line)) {
        std::stringstream ss(line);
        std::vector<long> f;
        std::string cell;
        while (std::getline(ss, cell, ',')) f.push_back(std::strtol(cell.c_str(), nullptr, 10));
        // columns: v1,v2,v3,v4,temp,start,fault_clear
        uint64_t packed = 0;
        for (int i = 0; i < 4; ++i) packed |= (uint64_t)(f[i] & 0xFFF) << (12 * i);
        dut->v_cells = packed;
        dut->temp = f[4] & 0xFFF;
        dut->start = f[5];
        dut->fault_clear = f[6];
        dut->sample_valid = 1;
        tick(dut, vcd);
        dut->sample_valid = 0;
        for (int k = 0; k < 3; ++k) tick(dut, vcd);  // ADC conversion gap
        out << (int)dut->state << ',' << (int)dut->contactor << ',' << (int)dut->precharge
            << ',' << (int)dut->bal_en << ',' << (int)dut->ov_fault << ','
            << (int)dut->uv_fault << ',' << (int)dut->ot_fault << '\n';
        ++rows;
    }
    vcd->close();
    dut->final();
    std::printf("replayed %d samples\n", rows);
    delete vcd;
    delete dut;
    return 0;
}
