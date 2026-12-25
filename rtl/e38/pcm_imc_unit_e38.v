//============================================================
// pcm_imc_unit_e38.v   (P2R-E38: the compute unit of the final design)
//============================================================
// The unit of E9.1 (rtl/e9/pcm_imc_unit_e9.v; same ports and parameters)
// with the final protection path:
//   U_AMU    rtl/e38/e38_map.v     the ROM of E9.2 unchanged; no address per lane,
//                                  no PCM address; the first row of a step is read ahead
//   U_EXACT  rtl/e38/e38_exact.v   eight banks and eight multipliers in place of 25
//   U_ADD    rtl/e37/e37_add.v     the sum register of U_EXACT in place of the delay
//                                  stages of the combiner
// Start, result and latency are those of E9.1 in every cycle, also in the inferences after
// the first one without a reset.
// Cycle s = datapath start: the first row of the banks is read before it, the others at
// the edges s+1, s+3, s+5; the sum is complete in cycle s+9, in which the PCM result is
// valid; result of the unit in cycle s+10.
// The ROM image and the bank contents are given to the simulation by +e9_rom=,
// +bank8= and +pcm_place= (scripts/e38/e38_run.sh).
// With -DE8_AS_PCM_IMC_UNIT the module is named pcm_imc_unit and replaces
// rtl/src/pcm_imc_unit.v in a compile (lenet5_top and the testbenches unchanged).
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps

`ifdef E8_AS_PCM_IMC_UNIT
module pcm_imc_unit #(          // compiled in place of rtl/src/pcm_imc_unit.v
`else
module pcm_imc_unit_e38 #(
`endif
    parameter integer K            = 25,
    parameter integer DATA_WIDTH   = 8,
    parameter integer ADDR_WIDTH   = 16,
    parameter integer ACC_WIDTH    = 24,
    parameter integer SRAM_TOTAL   = 3074,
    parameter integer PCM_TOTAL    = 58396,
    parameter integer SRAM_LATENCY = 2,    // not used (kept for the instance in lenet5_top)
    parameter integer PCM_LATENCY  = 8,
    parameter         DATA_DIR     = "",
    parameter         COMMON_DIR   = ""
)(
    input  wire                          clk,
    input  wire                          rst_n,
    input  wire                          start,

    // host CPU boot configuration (single source of truth)
    input  wire                          wr_en,
    input  wire [5:0]                    wr_addr,
    input  wire [31:0]                   wr_data,

    // K-lane MAC inputs
    input  wire [2:0]                    layer_id,
    input  wire [K*DATA_WIDTH-1:0]       v_bus,
    input  wire [K*ADDR_WIDTH-1:0]       orig_addr_bus,

    // primary outputs
    output wire signed [ACC_WIDTH-1:0]   mac_result,
    output wire                          result_valid,

    // debug / observability outputs
    output wire                          cfg_valid_dbg,
    output wire                          enable_drift_dbg,
    output wire [15:0]                   drift_t_dbg,
    output wire [K-1:0]                  sram_hit_dbg,
    output wire [K-1:0]                  pcm_hit_dbg,
    output wire [K-1:0]                  sram_oor_dbg,
    output wire [K-1:0]                  pcm_oor_dbg,

    // E8.5 address-map unit observability
    output wire                          amu_stall_dbg,
    output wire [31:0]                   amu_lookup_reads,
    output wire [31:0]                   amu_park_reads,
    output wire [31:0]                   amu_stall_cycles,
    output wire [31:0]                   amu_starts,
    output wire [2:0]                    amu_errors      // {queue, lane 0, mismatch}
);


    //--------------------------------------------------------
    // 1. layer_config_regfile (single source of truth)
    //--------------------------------------------------------
    wire [15:0] sram_base_w, sram_size_w;
    wire [15:0] pcm_base_w,  pcm_size_w;
    wire        cfg_valid_w;
    wire        enable_drift_w;
    wire [15:0] drift_t_w;

    layer_config_regfile #(
        .DATA_DIR(DATA_DIR)
    ) U_REGFILE (
        .clk(clk),
        .rst_n(rst_n),
        .wr_en(wr_en),
        .wr_addr(wr_addr),
        .wr_data(wr_data),
        .rd_addr(6'h00),       // not used at top level
        .rd_data(/* nc */),
        .layer_id(layer_id),
        .sram_base(sram_base_w),
        .sram_size(sram_size_w),
        .pcm_base(pcm_base_w),
        .pcm_size(pcm_size_w),
        .cfg_valid(cfg_valid_w),
        .enable_drift(enable_drift_w),
        .drift_t(drift_t_w)
    );

    assign cfg_valid_dbg    = cfg_valid_w;
    assign enable_drift_dbg = enable_drift_w;
    assign drift_t_dbg      = drift_t_w;

    //--------------------------------------------------------
    // 2. start gating (cfg_valid required)
    //--------------------------------------------------------
    // E8.5: the start pulse reaches the datapath when its entry is in the
    // address-map buffer (at once in the engines' timing; held otherwise)
    wire start_req = start & cfg_valid_w;
    wire start_internal;

    //--------------------------------------------------------
    // 3. address-map unit: place of the first protected weight of the step
    //    in the SRAM, and the 25 assignment bits
    //--------------------------------------------------------
    wire [11:0]  s0;
    wire [K-1:0] mask;
    wire         rd0, run, last;
    e38_map #(.CW(12), .SW(12)) U_AMU (
        .clk(clk), .rst_n(rst_n),
        .layer_id(layer_id), .a0(orig_addr_bus[ADDR_WIDTH-1:0]), .start_req(start_req), .base(sram_base_w), .run(run), .last(last),
        .start_go(start_internal), .stall(amu_stall_dbg), .rd0(rd0), .s0(s0), .mask(mask),
        .n_lookup_reads(amu_lookup_reads), .n_park_reads(amu_park_reads)
    );
`ifndef SYNTHESIS
    reg [31:0] n_start, n_stall;  reg [2:0] err;            // counters and flags of the simulation
    always @(posedge clk)
        if (!rst_n) begin n_start <= 0; n_stall <= 0; err <= 3'd0; end
        else begin
            if (start_req) n_start <= n_start + 1;
            if (amu_stall_dbg) n_stall <= n_stall + 1;
            if (start_req && !U_AMU.lv) err[1] <= 1'b1;
            if (U_AMU.U_CORE.err_queue) err[2] <= 1'b1;
        end
    assign amu_starts = n_start; assign amu_stall_cycles = n_stall; assign amu_errors = err;
`else
    assign amu_starts = 32'd0; assign amu_stall_cycles = 32'd0; assign amu_errors = 3'd0;
`endif
    assign sram_hit_dbg  = mask;
    assign pcm_hit_dbg   = ~mask;
    assign sram_oor_dbg  = {K{1'b0}};
    assign pcm_oor_dbg   = {K{1'b0}};

    //--------------------------------------------------------
    // 4. exact products of the protected weights: eight banks, eight
    //    multipliers, up to four turns; the sum is held until the PCM
    //    result arrives
    //--------------------------------------------------------
    wire signed [ACC_WIDTH-1:0] exact_sum;
    e38_exact #(.LIST(0), .SW(12)) U_EXACT (
        .clk(clk), .rst_n(rst_n), .rd0(rd0), .go(start_internal), .s0(s0), .mask(mask), .n(5'd0), .v_bus(v_bus),
        .run(run), .last(last), .sum(exact_sum)
    );

`ifndef SYNTHESIS
    // the testbenches count the protected reads of a step in the scope of the former pool
    generate if (1) begin : U_SPOOL
        reg [K-1:0] hit_s1, hit_reg_bus;
        always @(posedge clk or negedge rst_n)
            if (!rst_n) begin hit_s1 <= 0; hit_reg_bus <= 0; end
            else begin hit_s1 <= mask & {K{start_internal}}; hit_reg_bus <= hit_s1; end
    end endgenerate
`endif

    //--------------------------------------------------------
    // 5. PCM crossbar: every weight at its place, the protected cells vacated
    //--------------------------------------------------------
    wire signed [ACC_WIDTH-1:0] pcm_partial_w;
    wire                        pcm_valid_w;

    e37_crossbar_in_place #(
        .K(K), .DATA_WIDTH(DATA_WIDTH), .ADDR_WIDTH(ADDR_WIDTH), .ACC_WIDTH(ACC_WIDTH), .PCM_TOTAL(PCM_TOTAL),
        .MULTI_CYCLE_LATENCY(PCM_LATENCY), .DATA_DIR(DATA_DIR), .COMMON_DIR(COMMON_DIR)
    ) U_PCB (
        .clk(clk), .rst_n(rst_n), .start(start_internal),
        .layer_id(layer_id), .v_bus(v_bus), .addr_bus(orig_addr_bus), .vacated(mask),
        .enable_drift(enable_drift_w), .drift_t(drift_t_w),
        .mac_result(pcm_partial_w), .result_valid(pcm_valid_w)
    );

    //--------------------------------------------------------
    // 6. exact sum + PCM partial sum
    //--------------------------------------------------------
    e37_add U_ADD (
        .clk(clk), .rst_n(rst_n), .exact_sum(exact_sum), .pcm_partial(pcm_partial_w), .pcm_valid(pcm_valid_w),
        .mac_result(mac_result), .result_valid(result_valid)
    );

endmodule
