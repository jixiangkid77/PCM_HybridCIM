//============================================================
// e36_dmap_top.v   (P2R-E36: the protection path with the direct map)
//============================================================
// Same ports as e36_map_top.v and e36_list_top.v.
//============================================================
`timescale 1ns/1ps
module e36_dmap_top (input wire clk, rst_n, input wire [2:0] layer_id, input wire [399:0] orig_addr_bus, input wire start_req, input wire [199:0] v_bus,
    input wire [15:0] sram_base, sram_size, pcm_base, pcm_size, output wire start_go, stall, output wire signed [23:0] sum);
    wire [6:0] q0; wire [4:0] m0; wire [24:0] mask, hit; wire [199:0] w;
    e36_dptr U_PTR (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(orig_addr_bus[15:0]), .start_req(start_req), .start_go(start_go), .stall(stall),
        .q0(q0), .m0(m0), .mask(mask), .n_lookup_reads(), .n_park_reads());
    e36_dpool U_POOL (.clk(clk), .rst_n(rst_n), .go(start_go), .q0(q0), .m0(m0), .mask(mask), .weight_bus(w), .hit_reg_bus(hit));
    sram_mac U_SMAC (.clk(clk), .rst_n(rst_n), .v_bus(v_bus), .weight_bus(w), .in_sram_bus(hit), .mac_partial(sum));
endmodule
