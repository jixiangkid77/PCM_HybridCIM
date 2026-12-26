//============================================================
// tb_e41_gate.v   (P2R-E41: the netlists with the steps of scripts/e41/e41_stim.py, for function and activity)
//============================================================
// +steps=<file> one line per step: first place (or row), protected lanes, activations, cycles to the
// next start, expected sum. +mem=<file> the words of the banks. The outputs of a bank go to 0 1.5 ns
// after the edge of a read and show the word after 9.3 ns, as in the post-layout simulation of E37.
// Schedule as in tb_e41_exact.v: the inputs change three cycles before the start of their step.
//============================================================
`timescale 1ns/1ps
module tb_e41_gate;
    localparam integer K = `E41_K, LM = `E41_LM, M = 1 << LM, SW = 12;
    reg clk = 0, rst_n = 0, rd0 = 0, go = 0;
    always #5 clk = ~clk;
    reg  [SW-1:0] s0 = 0; reg [K-1:0] mask = 0; reg [K*8-1:0] v = 0; reg [$clog2(K+1)-1:0] num = 0;
    wire [M-1:0] en; wire [SW-LM-1:0] row; reg [M*8-1:0] q = 0; wire done; wire signed [23:0] sum;
`ifdef E41_FULL
    e41_full  DUT (.clk(clk), .rst_n(rst_n), .rd0(rd0), .go(go), .row0(s0[SW-1:LM]), .v_bus(v), .bank_en(en), .bank_row(row), .bank_q(q), .done(done), .sum(sum));
`else
    e41_exact DUT (.clk(clk), .rst_n(rst_n), .rd0(rd0), .go(go), .s0(s0), .num(num), .mask(mask), .v_bus(v), .bank_en(en), .bank_row(row), .bank_q(q), .done(done), .sum(sum));
`endif
    reg [7:0] mem [0:(1<<SW)-1];
    genvar b;
    generate for (b = 0; b < M; b = b + 1) begin : BK
        reg [SW-LM-1:0] at;
        always @(posedge clk) if (en[b] === 1'b1) begin
            at = row;
            q[b*8 +: 8] <= #1.5 8'd0;
            q[b*8 +: 8] <= #9.3 mem[{at, b[LM-1:0]}];
        end
    end endgenerate
    integer f, n, i, c, gap, steps = 0, seen = 0, wrong = 0, words = 0, cycles = 0;
    reg signed [23:0] e, want [0:3];
    reg [8*200-1:0] fn;
    reg [SW-1:0] ns; reg [K-1:0] nm; reg [K*8-1:0] nv;
    always @(posedge clk) begin
        for (i = 0; i < M; i = i + 1) words = words + (en[i] === 1'b1);
        if (done === 1'b1) begin if (sum !== want[seen % 4]) wrong = wrong + 1; seen = seen + 1; end
    end
    initial begin
        if ($value$plusargs("mem=%s", fn)) $readmemh(fn, mem);
        if (!$value$plusargs("steps=%s", fn)) $finish;
        f = $fopen(fn, "r");
        repeat (4) @(posedge clk); #1 rst_n = 1; repeat (2) @(posedge clk); #1;
        if ($value$plusargs("vcd=%s", fn)) begin $dumpfile(fn); $dumpvars(0, DUT); end
        n = $fscanf(f, "%h %h %h %d %d", ns, nm, nv, gap, e);
        while (n == 5) begin
            s0 = ns; mask = nm; v = nv; want[steps % 4] = e; steps = steps + 1; cycles = cycles + gap;
            num = 0; for (c = 0; c < K; c = c + 1) num = num + nm[c];
            @(posedge clk); #1 rd0 = 1; @(posedge clk); #1 rd0 = 0; @(posedge clk); #1 go = 1; @(posedge clk); #1 go = 0;
            for (c = 4; c < gap; c = c + 1) begin @(posedge clk); #1; end
            n = $fscanf(f, "%h %h %h %d %d", ns, nm, nv, gap, e);
        end
        $dumpoff;
        repeat (30) @(posedge clk);
        #1 $display("E41: %0d steps in %0d cycles, %0d words read, %0d wrong", steps, cycles, words, wrong);
        $display("RESULT: %s", steps == seen && wrong == 0 ? "PASS" : "FAIL");
        $finish;
    end
endmodule
