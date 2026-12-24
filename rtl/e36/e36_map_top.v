//============================================================
// e36_map_top.v   (P2R-E36: the protected path of the accelerator)
//============================================================
// The address-map unit of E9.1, the banked pool with clock gating of
// E10.2a and rtl/src/sram_mac.v, connected as in rtl/e9/pcm_imc_unit_e9.v
// with one read per step (E85C_READ_ONCE). The PCM slots of the address
// map leave the module, as in the accelerator.
//============================================================
`timescale 1ns/1ps
module e36_map_top (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [2:0]   layer_id,
    input  wire [399:0] orig_addr_bus,
    input  wire         start_req,
    input  wire [199:0] v_bus,
    input  wire [15:0]  sram_base, sram_size, pcm_base, pcm_size,
    output wire         start_go,
    output wire         stall,
    output wire signed [23:0] sum
);
    wire [24:0]  s_hit, hit_r;
    wire [399:0] s_addr;
    wire [199:0] w;
    amu9_top U_AMU (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .orig_addr_bus(orig_addr_bus), .start_req(start_req),
                    .sram_base(sram_base), .sram_size(sram_size), .pcm_base(pcm_base), .pcm_size(pcm_size),
                    .sram_hit(s_hit), .sram_oor(), .sram_pool_addr_bus(s_addr), .pcm_hit(), .pcm_oor(), .pcm_pool_addr_bus(),
                    .start_go(start_go), .stall(stall), .n_lookup_reads(), .n_park_reads(), .n_stall_cycles(), .n_starts(), .errors());
    sram_pool_25bank_2c U_SPOOL (.clk(clk), .rst_n(rst_n), .addr_bus(s_addr), .hit_bus(s_hit & {25{start_go}}),
                                 .weight_bus(w), .hit_reg_bus(hit_r));
    sram_mac U_SMAC (.clk(clk), .rst_n(rst_n), .v_bus(v_bus), .weight_bus(w), .in_sram_bus(hit_r), .mac_partial(sum));
endmodule
