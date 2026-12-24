// records the inputs of the combiner in the full inference, one line per change (P2R-E36)
`timescale 1ns/1ps
module e36_comb_trace (input wire clk, input wire rst_n, input wire start, input wire signed [23:0] sram_partial, input wire signed [23:0] pcm_partial,
                   input wire pcm_valid, input wire signed [23:0] mac_result, input wire result_valid);
    integer f, c; reg [49:0] last; reg [8*200-1:0] p;
    initial begin f = 0; c = 0; last = {50{1'b1}}; if ($value$plusargs("comb_trace=%s", p)) f = $fopen(p, "w"); end
    always @(negedge clk) if (rst_n && f != 0) begin
        if ({start, pcm_valid, sram_partial, pcm_partial} !== last) $fwrite(f, "%0d %b %b %h %h\n", c, start, pcm_valid, sram_partial, pcm_partial);
        last = {start, pcm_valid, sram_partial, pcm_partial};
        if (result_valid) $fwrite(f, "R %0d %h\n", c, mac_result);
        c = c + 1;
    end
endmodule
bind combiner e36_comb_trace U_CT (.*);
