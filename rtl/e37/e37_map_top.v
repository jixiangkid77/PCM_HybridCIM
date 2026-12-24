//============================================================
// e37_map_top.v   (P2R-E37: the protection path of the final design alone)
// E37_NET: the blocks are netlists, which have no parameters.
//============================================================
`timescale 1ns/1ps
`ifndef E37_SW
 `define E37_SW 12
`endif
`ifndef E37_CW
 `define E37_CW 12
`endif
module e37_map_top (input wire clk, rst_n, input wire [2:0] layer_id, input wire [15:0] a0, input wire start_req, input wire [199:0] v_bus,
    input wire [15:0] base, input wire signed [23:0] pcm_partial, input wire pcm_valid, output wire start_go, stall, output wire signed [23:0] mac_result, output wire result_valid);
    wire [`E37_SW-1:0] s0; wire [24:0] mask; wire signed [23:0] sum;
`ifdef E37_NET
 `define E37_P(x)
`else
 `define E37_P(x) #x
`endif
    e37_map `E37_P((.CW(`E37_CW), .SW(`E37_SW))) U_LOC (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .start_req(start_req), .base(base),
        .start_go(start_go), .stall(stall), .s0(s0), .mask(mask), .n_lookup_reads(), .n_park_reads(), .n_stall_cycles(), .n_starts(), .errors());
    e37_exact `E37_P((.LIST(0), .SW(`E37_SW))) U_EXACT (.clk(clk), .rst_n(rst_n), .go(start_go), .s0(s0), .mask(mask), .n(5'd0), .v_bus(v_bus), .sum(sum));
    e37_add U_ADD (.clk(clk), .rst_n(rst_n), .exact_sum(sum), .pcm_partial(pcm_partial), .pcm_valid(pcm_valid), .mac_result(mac_result), .result_valid(result_valid));
endmodule
