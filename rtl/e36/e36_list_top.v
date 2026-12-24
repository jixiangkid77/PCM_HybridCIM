//============================================================
// e36_list_top.v   (P2R-E36: the list unit)
//============================================================
// Exact path of the protected weights as a correction unit that keeps a
// list: pointer unit (e36_ptr), banked list (e36_pool) and the 25
// multipliers with their adder (rtl/src/sram_mac.v, unchanged). Same
// inputs and same result, in the same cycle, as the address map, banked
// pool and sram_mac of the accelerator (e36_map_top).
//============================================================
`timescale 1ns/1ps
module e36_list_top (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [2:0]   layer_id,
    input  wire [399:0] orig_addr_bus,
    input  wire         start_req,
    input  wire [199:0] v_bus,
    input  wire [15:0]  sram_base, sram_size, pcm_base, pcm_size,    // not used
    output wire         start_go,
    output wire         stall,
    output wire signed [23:0] sum
);
    wire [6:0]   q0;
    wire [4:0]   m0, n;
    wire [199:0] v_sel, w_sel;
    wire [24:0]  hit;
    e36_ptr  U_PTR  (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(orig_addr_bus[15:0]), .start_req(start_req),
                     .start_go(start_go), .stall(stall), .q0(q0), .m0(m0), .n(n), .n_lookup_reads(), .n_park_reads());
    e36_pool U_POOL (.clk(clk), .rst_n(rst_n), .go(start_go), .q0(q0), .m0(m0), .n(n), .v_bus(v_bus),
                     .v_sel(v_sel), .w_sel(w_sel), .hit(hit));
    sram_mac U_SMAC (.clk(clk), .rst_n(rst_n), .v_bus(v_sel), .weight_bus(w_sel), .in_sram_bus(hit), .mac_partial(sum));
endmodule
