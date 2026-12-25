//============================================================
// e38_mac.v   (P2R-E38: the eight products of a turn added to the sum)
//============================================================
// Combinational; its registers are in rtl/e38/e38_exact.v and leave it two cycles.
//============================================================
`timescale 1ns/1ps
module e38_mac (
    input  wire [63:0]        v,
    input  wire [63:0]        w,
    input  wire signed [23:0] sum,
    output reg  signed [23:0] next
);
    integer j;
    always @(*) begin
        next = sum;
        for (j = 0; j < 8; j = j + 1) next = next + $signed(v[j*8 +: 8]) * $signed(w[j*8 +: 8]);
    end
endmodule
