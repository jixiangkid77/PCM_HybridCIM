//============================================================
// tb_e37_entry.v   (P2R-E37: bench of the entry computation)
//============================================================
// e37_entry against rtl/e8/amu_entry.v: every lane-0 address of an inference in
// its order (conv1 and conv2 by entry, the fully connected layers by output and
// group of 25 inputs), then 200,000 addresses that follow each other by a stride
// of 25, by the end of an input vector, or at random, also out of range and with
// a change of layer, held for 1 to 30 cycles. Checked: v and e whenever same is
// high, same at most three cycles after the change and stable, and same in the
// next cycle for every consecutive entry held for at least three cycles.
//============================================================
`timescale 1ns/1ps
module tb_e37_entry;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg  [2:0]  l = 0;
    reg  [15:0] a = 0;
    wire busy, same, upd, v, rv, rf;
    wire [2:0]  lu;
    wire [11:0] e, re;
    wire [8:0]  rfl, rd;
    reg  en; always @(*) if (!clk) en = busy | ~rst_n;
    wire gclk = clk & en;
    e37_entry DUT (.clk(gclk), .rst_n(rst_n), .layer_id(l), .a0(a), .busy(busy), .same(same), .upd(upd), .layer(lu), .v(v), .e(e));
    amu_entry REF (.layer_id(l), .a0(a), .v0(rv), .e0(re), .flat0(rfl), .in_dim(rd), .is_fc(rf));
    reg gv; reg [11:0] ge;                               // the entry given last
    always @(posedge clk) if (upd) begin gv <= v; ge <= e; end
    integer n = 0, bad = 0, late = 0, quick = 0, q1, i, j, k, w, since, seed = 7;
    task hold(input integer cyc, input integer must_be_quick);
        begin
            for (since = 0; since < cyc; since = since + 1) begin
                @(negedge clk);
                if (same) begin n = n + 1; if (gv !== rv || (rv && ge !== re)) bad = bad + 1; end
                if (since == 1 && same) quick = quick + 1;
                if (since == 1 && must_be_quick != 0 && !same) late = late + 1;
                if (since >= 4 && !same) late = late + 1;
                @(posedge clk); #1;
            end
        end
    endtask
    task fc(input [2:0] layer, input integer outs, input integer dim);
        for (i = 0; i < outs; i = i + 1) for (j = 0; j < dim; j = j + 25) begin l = layer; a = i * dim + j; hold(14, (i != 0) || (j != 0)); end
    endtask
    initial begin
        repeat (3) @(posedge clk); #1 rst_n = 1;
        for (k = 0; k < 6; k = k + 1)  begin l = 0; a = 25 * k; hold(24, 0); end
        for (k = 0; k < 96; k = k + 1) begin l = 1; a = 25 * k; hold(24, 0); end
        fc(3'd2, 120, 400); fc(3'd3, 84, 120); fc(3'd4, 10, 84);
        $display("E37 entry: inference order: %0d cycles compared, %0d wrong, %0d late, %0d entries in the next cycle", n, bad, late, quick);
        q1 = quick;
        for (k = 0; k < 200000; k = k + 1) begin
            w = $random(seed) & 15;
            if (w < 9) a = a + 25; else if (w < 12) a = a + (l == 3 ? 20 : l == 4 ? 9 : 25);
            else if (w < 14) a = $random(seed); else if (w == 14) a = ($random(seed) & 2047) * 25; else l = $random(seed);
            hold(1 + ($random(seed) & 7) + ((w == 3) ? 22 : 0), 0);
        end
        $display("E37 entry: with random addresses: %0d cycles compared, %0d wrong, %0d late", n, bad, late);
        if (bad == 0 && late == 0 && q1 == 2377) $display("RESULT: PASS"); else $display("RESULT: FAIL");
        $finish;
    end
endmodule
