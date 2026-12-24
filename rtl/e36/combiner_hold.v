//============================================================
// combiner_hold.v   (P2R-E36: the combiner with one hold register for the exact sum)
//============================================================
// rtl/synth/combiner.v delays the exact sum by six stages of 24 bit
// that are clocked in every cycle until the PCM result arrives. A step
// starts no earlier than ten cycles after the one before, so one
// register, loaded in the cycle in which the exact sum is valid (three
// cycles after the start), holds it until then. Same ports, same
// outputs in every cycle in which result_valid is high.
//============================================================
`timescale 1ns/1ps
module combiner_hold #(
    parameter integer ACC_WIDTH = 24
)(
    input  wire                        clk,
    input  wire                        rst_n,
    input  wire                        start,
    input  wire signed [ACC_WIDTH-1:0] sram_partial,
    input  wire signed [ACC_WIDTH-1:0] pcm_partial,
    input  wire                        pcm_valid,
    output reg  signed [ACC_WIDTH-1:0] mac_result,
    output reg                         result_valid
);
    reg [2:0] st;
    reg signed [ACC_WIDTH-1:0] hold;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= 3'b000; result_valid <= 1'b0;
        end else begin
            st <= {st[1:0], start}; result_valid <= pcm_valid;
        end
    always @(posedge clk) if (st[2])     hold       <= sram_partial;
    always @(posedge clk) if (pcm_valid) mac_result <= hold + pcm_partial;
endmodule
