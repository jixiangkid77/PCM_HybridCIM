//============================================================
// e37_word.v   (P2R-E37: selection of the buffered word of the current entry)
//============================================================
// Eight words of W bits, one selected by a register. The decoded select lines
// drive W gates each and pass a buffer; the synthesis flow adds none itself.
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_word #(parameter integer W = 37) (input wire [8*W-1:0] words, input wire [2:0] sel, output wire [W-1:0] q);
    wire [7:0] hot = 8'd1 << sel;
    wire [7:0] line;
    genvar g, b;
    generate
        for (g = 0; g < 8; g = g + 1) begin : S
`ifdef SYNTHESIS
            sky130_fd_sc_hd__buf_8 U_BUF (.A(hot[g]), .X(line[g]));
`else
            assign line[g] = hot[g];
`endif
        end
        for (b = 0; b < W; b = b + 1) begin : B
            wire [7:0] of;
            for (g = 0; g < 8; g = g + 1) begin : S assign of[g] = words[g*W+b] & line[g]; end
            assign q[b] = |of;
        end
    endgenerate
endmodule
