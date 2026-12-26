//============================================================
// tb_e41_full.v   (P2R-E41: the digital computation of all weights against a sum formed here)
//============================================================
// Banks, clock and schedule as in tb_e41_exact.v, one step every 10 cycles.
//============================================================
`timescale 1ns/1ps
module tb_e41_full;
`ifndef E41_K
 `define E41_K 25
`endif
`ifndef E41_LM
 `define E41_LM 3
`endif
    localparam integer K = `E41_K, LM = `E41_LM, M = 1 << LM, SW = 14, Q = (K + M - 1) / M, L = 2*Q + 1 + (M > 8 ? 2 : 0);
    reg clk = 0, rst_n = 0, rd0 = 0, go = 0;
    always #5 clk = ~clk;
    reg [SW-LM-1:0] row0 = 0; reg [K*8-1:0] v = 0;
    wire [M-1:0] en; wire [SW-LM-1:0] row; reg [M*8-1:0] q = 0; wire done; wire signed [23:0] sum;
    e41_full #(.K(K), .LM(LM), .SW(SW)) DUT (.clk(clk), .rst_n(rst_n), .rd0(rd0), .go(go), .row0(row0), .v_bus(v), .bank_en(en), .bank_row(row), .bank_q(q), .done(done), .sum(sum));
    reg [7:0] mem [0:(1<<SW)-1];
    genvar g;
    generate for (g = 0; g < M; g = g + 1) begin : BK
        always @(posedge clk) if (en[g]) begin
            q[g*8 +: 8] <= #1  ~mem[{row, g[LM-1:0]}];
            q[g*8 +: 8] <= #18  mem[{row, g[LM-1:0]}];
        end
    end endgenerate
    integer b, words = 0, i, steps, start, wrong = 0, late = 0, seed = 41, now = 0, wr = 0, seen = 0, at [0:7];
    reg signed [23:0] ref_sum, want [0:7];
    always @(posedge clk) begin
        for (b = 0; b < M; b = b + 1) words = words + en[b];
        if (done === 1'b1) begin
            if (now != at[seen % 8]) late = late + 1;
            if (sum !== want[seen % 8]) wrong = wrong + 1;
            seen = seen + 1;
        end
        now = now + 1;
    end
    initial begin
        for (i = 0; i < (1 << SW); i = i + 1) mem[i] = $random(seed);
        repeat (4) @(posedge clk); #1 rst_n = 1;
        start = now + 5;
        for (steps = 0; steps < 20000; steps = steps + 1) begin
            while (now < start - 3) begin @(posedge clk); #1; end
            row0 = $random(seed); row0 = row0 % ((1 << (SW-LM)) - Q);
            for (i = 0; i < K; i = i + 1) v[i*8 +: 8] = $random(seed);
            ref_sum = 0;
            for (i = 0; i < K; i = i + 1) ref_sum = ref_sum + $signed(v[i*8 +: 8]) * $signed(mem[row0 * M + i]);
            at[wr % 8] = start + L; want[wr % 8] = ref_sum; wr = wr + 1;
            @(posedge clk); #1 rd0 = 1;
            @(posedge clk); #1 rd0 = 0;
            @(posedge clk); #1 go = 1;
            @(posedge clk); #1 go = 0;
            start = start + 10;
        end
        repeat (20) @(posedge clk);
        #1 $display("E41: all digital, K = %0d, M = %0d: %0d steps, one every 10 cycles, sum complete %0d cycles after the start, %0d wrong, %0d in another cycle; %0d words read for %0d weights", K, M, steps, L, wrong, late, words, steps * K);
        $display("RESULT: %s", seen == steps && wrong == 0 && late == 0 && words == steps * K ? "PASS" : "FAIL");
        $finish;
    end
endmodule
