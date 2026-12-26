//============================================================
// tb_e41_exact.v   (P2R-E41: random and corner placements on the exact path)
//============================================================
// Every step: a first place, a set of protected lanes and activations. The banks hold random
// weights. Their outputs are wrong from 1 ns after the edge of a read and show the word 18 ns
// after it, the access at the slow corner of -40 C; the clock has 10 ns. The inputs of a step
// change three cycles before its start and stand until those of the next one. The steps start
// every E41_PACE cycles (10, for a conversion of nine), or as soon as the path allows it. The
// sum must be there in the cycle of done and equal the sum formed here from the same places;
// the cycle of done is checked against the number of rows, with EARLY those that the step
// takes. A bank may not be read in two cycles in a row. Densities from 0 to 1, all lanes, no
// lane, single lanes, runs; every first bank with all lanes set.
//============================================================
`timescale 1ns/1ps
module tb_e41_exact;
`ifndef E41_K
 `define E41_K 25
`endif
`ifndef E41_LM
 `define E41_LM 3
`endif
`ifndef E41_SEL
 `define E41_SEL 0
`endif
`ifndef E41_EARLY
 `define E41_EARLY 0
`endif
`ifndef E41_GAPS
 `define E41_GAPS 0
`endif
`ifndef E41_NUM
 `define E41_NUM 0
`endif
`ifndef E41_PACE
 `define E41_PACE 10
`endif
    localparam integer K = `E41_K, LM = `E41_LM, M = 1 << LM, SW = 14, R = `E41_GAPS != 0 ? (K + M - 1) / M : (K + 2*M - 2) / M, X = M > 8 ? 2 : 0;
    reg clk = 0, rst_n = 0, rd0 = 0, go = 0;
    always #5 clk = ~clk;
    reg  [SW-1:0] s0 = 0; reg [$clog2(K+1)-1:0] num = 0; reg [K-1:0] mask = 0; reg [K*8-1:0] v = 0;
    wire [M-1:0] en; wire [SW-LM-1:0] row; reg [M*8-1:0] q = 0; wire done; wire signed [23:0] sum;
    e41_exact #(.K(K), .LM(LM), .SW(SW), .SEL(`E41_SEL), .EARLY(`E41_EARLY), .GAPS(`E41_GAPS), .NUM(`E41_NUM)) DUT (.clk(clk), .rst_n(rst_n), .rd0(rd0), .go(go),
        .s0(s0), .num(num), .mask(mask), .v_bus(v), .bank_en(en), .bank_row(row), .bank_q(q), .done(done), .sum(sum));
    reg [7:0] mem [0:(1<<SW)-1];
    integer words = 0, close = 0, wrong = 0, late = 0;
    genvar g;
    generate for (g = 0; g < M; g = g + 1) begin : BK
        reg en1 = 0;
        always @(posedge clk) begin
            en1 <= en[g];
            if (en[g]) begin
                q[g*8 +: 8] <= #1  ~mem[{row, g[LM-1:0]}];
                q[g*8 +: 8] <= #18  mem[{row, g[LM-1:0]}];
            end
        end
    end endgenerate
    integer b;
    reg [M-1:0] ep = 0;
    always @(posedge clk) begin
        ep <= en;
        for (b = 0; b < M; b = b + 1) begin words = words + en[b]; close = close + (en[b] & ep[b]); end
    end

    // the cycle of done and the sum in it, for the steps in the order of their starts
    integer now = 0, wr = 0, seen = 0, at [0:7];
    reg signed [23:0] want [0:7];
    always @(posedge clk) begin
        if (done === 1'b1) begin
            if (now != at[seen % 8]) late = late + 1;
            if (sum !== want[seen % 8]) begin wrong = wrong + 1; if (wrong < 4) $display("step %0d: sum %0d, expected %0d", seen, sum, want[seen % 8]); end
            seen = seen + 1;
        end
        now = now + 1;
    end
    integer i, n, p, steps, start, rows, moved = 0, seed = 41, dens, most = 0, need = 0;
    reg signed [23:0] ref_sum;
    initial begin
        for (i = 0; i < (1 << SW); i = i + 1) mem[i] = $random(seed);
        repeat (4) @(posedge clk); #1 rst_n = 1;
        start = now + 5;
        for (steps = 0; steps < 20000 + M; steps = steps + 1) begin
            while (now < start - 3) begin @(posedge clk); #1; end
            s0 = $random(seed); s0 = s0 % ((1 << SW) - K - M);
            for (i = 0; i < K; i = i + 1) v[i*8 +: 8] = $random(seed);
            dens = $random(seed) & 255;
            case (steps % 8)
                0: mask = 0;
                1: mask = {K{1'b1}};
                2: begin mask = 0; mask[(($random(seed) >>> 1) & 'h7fff) % K] = 1'b1; end
                3: mask = {K{1'b1}} >> (dens % K);
                4: mask = {K{1'b1}} << (dens % K);
                default: for (i = 0; i < K; i = i + 1) mask[i] = ($random(seed) & 255) < dens;
            endcase
            if (steps >= 20000) begin s0 = {s0[SW-1:LM], {LM{1'b0}}} + (steps - 20000); mask = {K{1'b1}}; end
            n = 0; for (i = 0; i < K; i = i + 1) n = n + mask[i];
            if (`E41_GAPS != 0 && s0 % M + n > R * M) begin s0 = (s0 / M + 1) * M; moved = moved + 1; end      // a gap before the step
            num = n; p = s0; ref_sum = 0;
            for (i = 0; i < K; i = i + 1) if (mask[i]) begin ref_sum = ref_sum + $signed(v[i*8 +: 8]) * $signed(mem[p]); p = p + 1; end
            need = need + n;
            rows = (s0 % M + n + M - 1) / M; if (rows < 1) rows = 1;
            if (rows > most) most = rows;
            if (`E41_EARLY == 0) rows = R;
            at[wr % 8] = start + 2 * rows + 1 + X; want[wr % 8] = ref_sum; wr = wr + 1;
            @(posedge clk); #1 rd0 = 1;
            @(posedge clk); #1 rd0 = 0;
            @(posedge clk); #1 go = 1;
            @(posedge clk); #1 go = 0;
            start = start + (2 * rows + 2 > `E41_PACE ? 2 * rows + 2 : `E41_PACE);
        end
        repeat (4 * R + 20) @(posedge clk);
        #1 if (seen != steps) late = late + 1;
        $display("E41: K = %0d, M = %0d, R = %0d, GAPS = %0d, SEL = %0d, NUM = %0d, EARLY = %0d: %0d steps, one every %0d cycles or later (mean %0.2f), %0d wrong, %0d in another cycle; %0d words read for %0d protected weights, %0d reads too close, at most %0d rows; %0d steps after a gap",
                 K, M, R, `E41_GAPS, `E41_SEL, `E41_NUM, `E41_EARLY, steps, `E41_PACE, 1.0 * start / steps, wrong, late, words, need, close, most, moved);
        $display("RESULT: %s", wrong == 0 && late == 0 && words == need && close == 0 && most == R ? "PASS" : "FAIL");
        $finish;
    end
endmodule
