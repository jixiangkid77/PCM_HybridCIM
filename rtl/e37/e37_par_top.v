//============================================================
// e37_par_top.v   (P2R-E37: the protection path with 25 banks and 25 multipliers alone)
// E37_NET: the blocks are netlists, which have no parameters.
//============================================================
`timescale 1ns/1ps
module e37_par_top (input wire clk, rst_n, input wire [2:0] layer_id, input wire [15:0] a0, input wire start_req, input wire [199:0] v_bus,
    input wire [15:0] base, input wire signed [23:0] pcm_partial, input wire pcm_valid, output wire start_go, stall, output wire signed [23:0] mac_result, output wire result_valid);
    wire [6:0] q0; wire [4:0] m0; wire [24:0] mask; wire signed [23:0] sum;
    e37_dptr U_LOC (.clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .start_req(start_req),
        .start_go(start_go), .stall(stall), .q0(q0), .m0(m0), .mask(mask), .n_lookup_reads(), .n_park_reads());
    e37_par U_EXACT (.clk(clk), .rst_n(rst_n), .go(start_go), .q0(q0), .m0(m0), .mask(mask), .v_bus(v_bus), .sum(sum));
    e37_add U_ADD (.clk(clk), .rst_n(rst_n), .exact_sum(sum), .pcm_partial(pcm_partial), .pcm_valid(pcm_valid), .mac_result(mac_result), .result_valid(result_valid));
endmodule
