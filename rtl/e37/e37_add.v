//============================================================
// e37_add.v   (P2R-E37: the exact sum and the PCM result of a step)
//============================================================
// The combiner of the final design. The register of rtl/e37/e37_exact.v
// holds the exact sum until the PCM result arrives, so nothing is delayed
// here: the two are added in the cycle in which the PCM result is valid.
// Same outputs in the same cycles as rtl/src/combiner.v.
//============================================================
`timescale 1ns/1ps
module e37_add (
    input  wire               clk,
    input  wire               rst_n,
    input  wire signed [23:0] exact_sum,
    input  wire signed [23:0] pcm_partial,
    input  wire               pcm_valid,
    output reg  signed [23:0] mac_result,
    output reg                result_valid
);
    always @(posedge clk or negedge rst_n) if (!rst_n) result_valid <= 1'b0; else result_valid <= pcm_valid;
    always @(posedge clk) if (pcm_valid) mac_result <= exact_sum + pcm_partial;
endmodule
