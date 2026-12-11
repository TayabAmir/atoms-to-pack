// Battery-management controller for a 4S string.
//
// Every sample_valid pulse delivers one ADC snapshot:
//   v_cells : N x 12-bit cell voltages, 1.25 mV / LSB  (code = V / 0.00125)
//   temp    : 12-bit temperature,  0.125 C / LSB, offset -40 C  (code = (T+40)*8)
//
// Protection: over-voltage, under-voltage, over-temperature. Each fault must
// be seen on DEBOUNCE consecutive samples before it trips (rejects ADC
// noise and load transients), then latches until fault_clear while healthy.
//
// Contactor FSM:  IDLE --start--> PRECHARGE --PRECHARGE_SAMPLES--> RUN
//                 any state --fault--> FAULT --fault_clear & healthy--> IDLE
//
// Passive balancing: bleed cell i while it sits more than BAL_DELTA above
// the lowest cell, never in FAULT, and never below BAL_MIN.
`default_nettype none

module bms_ctrl #(
    parameter integer N                 = 4,
    parameter integer W                 = 12,
    parameter integer OV_CODE           = 2920,  // 3.650 V
    parameter integer UV_CODE           = 2000,  // 2.500 V
    parameter integer OT_CODE           = 760,   // 55.0 C
    parameter integer BAL_DELTA         = 4,     // 5 mV
    parameter integer BAL_MIN           = 2560,  // 3.200 V
    parameter integer DEBOUNCE          = 4,
    parameter integer PRECHARGE_SAMPLES = 8
) (
    input  wire           clk,
    input  wire           rst_n,
    input  wire           sample_valid,
    input  wire [N*W-1:0] v_cells,
    input  wire [W-1:0]   temp,
    input  wire           start,
    input  wire           fault_clear,
    output reg  [1:0]     state,
    output wire           contactor,
    output wire           precharge,
    output reg  [N-1:0]   bal_en,
    output reg            ov_fault,
    output reg            uv_fault,
    output reg            ot_fault
);
    localparam [1:0] S_IDLE = 2'd0, S_PRECHARGE = 2'd1, S_RUN = 2'd2, S_FAULT = 2'd3;

    // Sized copies of the integer parameters, so every compare is width-exact
    localparam integer CW  = $clog2(DEBOUNCE + 1);
    localparam integer DM1 = DEBOUNCE - 1;
    localparam integer PM1 = PRECHARGE_SAMPLES - 1;
    localparam [W-1:0]  OV_C    = OV_CODE[W-1:0];
    localparam [W-1:0]  UV_C    = UV_CODE[W-1:0];
    localparam [W-1:0]  OT_C    = OT_CODE[W-1:0];
    localparam [W-1:0]  BALMIN  = BAL_MIN[W-1:0];
    localparam [W:0]    BALD    = BAL_DELTA[W:0];
    localparam [CW-1:0] DEB_C   = DEBOUNCE[CW-1:0];
    localparam [CW-1:0] DEB_M1  = DM1[CW-1:0];
    localparam [7:0]    PRE_M1  = PM1[7:0];

    // ---- combinational analysis of the current snapshot -------------------
    reg [W-1:0] vmin, vmax, vi;
    integer i;
    always @* begin
        vmin = {W{1'b1}};
        vmax = {W{1'b0}};
        for (i = 0; i < N; i = i + 1) begin
            vi = v_cells[i*W +: W];
            if (vi < vmin) vmin = vi;
            if (vi > vmax) vmax = vi;
        end
    end

    wire ov_now = (vmax > OV_C);
    wire uv_now = (vmin < UV_C);
    wire ot_now = (temp > OT_C);
    wire [W:0] bal_thr = {1'b0, vmin} + BALD;  // one extra bit: no overflow

    // ---- debounce counters -------------------------------------------------
    reg [CW-1:0] ov_cnt, uv_cnt, ot_cnt;
    reg [7:0]    pre_cnt;

    wire any_fault = ov_fault | uv_fault | ot_fault;
    wire healthy   = ~(ov_now | uv_now | ot_now);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            {ov_cnt, uv_cnt, ot_cnt} <= 0;
            {ov_fault, uv_fault, ot_fault} <= 3'b000;
            state   <= S_IDLE;
            pre_cnt <= 8'd0;
            bal_en  <= {N{1'b0}};
        end else if (sample_valid) begin
            // debounce + latch
            ov_cnt <= ov_now ? ((ov_cnt == DEB_C) ? ov_cnt : ov_cnt + 1'b1) : 0;
            uv_cnt <= uv_now ? ((uv_cnt == DEB_C) ? uv_cnt : uv_cnt + 1'b1) : 0;
            ot_cnt <= ot_now ? ((ot_cnt == DEB_C) ? ot_cnt : ot_cnt + 1'b1) : 0;
            if (ov_now && ov_cnt == DEB_M1) ov_fault <= 1'b1;
            if (uv_now && uv_cnt == DEB_M1) uv_fault <= 1'b1;
            if (ot_now && ot_cnt == DEB_M1) ot_fault <= 1'b1;

            case (state)
                S_IDLE: if (any_fault) state <= S_FAULT;
                        else if (start) begin
                            state   <= S_PRECHARGE;
                            pre_cnt <= 8'd0;
                        end
                S_PRECHARGE: if (any_fault) state <= S_FAULT;
                        else if (pre_cnt == PRE_M1) state <= S_RUN;
                        else pre_cnt <= pre_cnt + 1'b1;
                S_RUN:  if (any_fault) state <= S_FAULT;
                S_FAULT: if (fault_clear && healthy) begin
                            state <= S_IDLE;
                            {ov_fault, uv_fault, ot_fault} <= 3'b000;
                            {ov_cnt, uv_cnt, ot_cnt} <= 0;
                        end
            endcase

            for (i = 0; i < N; i = i + 1)
                bal_en[i] <= (state != S_FAULT) && !any_fault &&
                             ({1'b0, v_cells[i*W +: W]} > bal_thr) &&
                             (v_cells[i*W +: W] > BALMIN);
        end
    end

    assign contactor = (state == S_RUN) | (state == S_PRECHARGE);  // main negative
    assign precharge = (state == S_PRECHARGE);
endmodule

`default_nettype wire
