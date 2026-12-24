//============================================================
// e37_list_top.v   (P2R-E37: the same path with the list)
//============================================================
// Ports of e37_map_top.v; base is not used, since a pointer holds the place itself.
// E37_NET: the blocks are netlists, which have no parameters.
//============================================================
`timescale 1ns/1ps
`ifndef E37_SW
 `define E37_SW 12
`endif
module e37_list_top (input wire clk, rst_n, input wire [2:0] layer_id, input wire [15:0] a0, input wire start_req, input wire [199:0] v_bus,
    input wire [15:0] base, input wire signed [23:0] pcm_partial, input wire pcm_valid, output wire start_go, stall, output wire signed [23:0] mac_result, output wire result_valid);
    wire [`E37_SW-1:0] s0; wire [4:0] n; wire signed [23:0] sum;
`ifdef E37_NET
 `define E37_P(x)
`else
 `define E37_P(x) #x
`endif
    e37_ptr `E37_P((.SW(`E37_SW))) U_LOC (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .start_req(start_req),
        .start_go(start_go), .stall(stall), .s0(s0), .n(n), .n_lookup_reads(), .n_park_reads());
    e37_exact `E37_P((.LIST(1), .SW(`E37_SW))) U_EXACT (.clk(clk), .rst_n(rst_n), .go(start_go), .s0(s0), .mask(25'd0), .n(n), .v_bus(v_bus), .sum(sum));
    e37_add U_ADD (.clk(clk), .rst_n(rst_n), .exact_sum(sum), .pcm_partial(pcm_partial), .pcm_valid(pcm_valid), .mac_result(mac_result), .result_valid(result_valid));
endmodule
