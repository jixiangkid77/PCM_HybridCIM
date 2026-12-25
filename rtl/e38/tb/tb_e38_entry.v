//============================================================
// tb_e38_entry.v   (P2R-E38: bench of the entry computation)
//============================================================
// e38_entry against rtl/e8/amu_entry.v, with the addresses of tb_e37_entry.v: every
// lane-0 address of an inference in its order, then 200,000 addresses that follow each
// other by a stride of 25, by the end of an input vector, or at random, also out of
// range and with a change of layer, held for 1 to 30 cycles. Checked: v and e of the
// entry given last whenever same is high and no other entry is on its way out, same at
// most four cycles after the change, and same in the next cycle for every consecutive
// entry of a fully connected layer held for at least four cycles; with every upd its layer, e + 1 and whether
// another entry of the layer follows. At the end 300 times the last entry of a fully
// connected layer and then its first one, which has to come in the next cycle.
//============================================================
`timescale 1ns/1ps
module tb_e38_entry;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg  [2:0]  l = 0;
    reg  [15:0] a = 0;
    wire busy, change, fast, same, soon, known, upd, v, more, wrap, rv, rf;
    wire [2:0]  lu;
    wire [11:0] e, e1, re;
    wire [8:0]  rfl, rd;
    reg  en; always @(*) if (!clk) en = busy | ~rst_n;
    wire gclk = clk & en;
    e38_entry DUT (.clk(gclk), .rst_n(rst_n), .layer_id(l), .a0(a), .busy(busy), .change(change), .fast(fast), .same(same), .idle(), .soon(soon), .known(known), .upd(upd), .layer(lu), .v(v), .e(e), .e1(e1), .more(more), .wrap(wrap));
    amu_entry REF (.layer_id(l), .a0(a), .v0(rv), .e0(re), .flat0(rfl), .in_dim(rd), .is_fc(rf));
    reg gv; reg [11:0] ge;                               // the entry given last
    reg  [2:0]  l0; always @(posedge clk) l0 <= l;       // the layer of the entry given now: that of the cycle before
    wire [11:0] end_l = l0 == 2 ? 12'd2022 : l0 == 3 ? 12'd2442 : 12'd2482, first_l = l0 == 2 ? 12'd102 : l0 == 3 ? 12'd2022 : 12'd2442;
    wire        is_last = l0 >= 2 && l0 <= 4 && e + 12'd1 == end_l;
    always @(posedge clk) if (upd) begin
        gv <= v; ge <= e;
        if (lu !== l0 || (v && (e1 !== (wrap ? first_l : e + 12'd1) || (wrap && !is_last) || more !== (l0 >= 2 && l0 <= 4 && (!is_last || wrap))))) begin wrong = wrong + 1; if (wrong < 5) $display("E38 entry: %0t layer %0d %0d e %0d e1 %0d more %b", $time, lu, l0, e, e1, more); end
    end
    wire        nv = upd ? v : gv;                       // with the one given in this cycle
    wire [11:0] ne = upd ? e : ge;
    integer n = 0, bad = 0, wrong = 0, late = 0, quick = 0, q1, i, j, k, w, since, seed = 7;
    task hold(input integer cyc, input integer must_be_quick);
        begin
            for (since = 0; since < cyc; since = since + 1) begin
                @(negedge clk);
                if (same && !(soon && !upd)) begin n = n + 1; if (nv !== rv || (rv && ne !== re)) bad = bad + 1; end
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
        $display("E38 entry: inference order: %0d cycles compared, %0d wrong, %0d late, %0d entries in the next cycle", n, bad + wrong, late, quick);
        q1 = quick;
        for (k = 0; k < 200000; k = k + 1) begin
            w = $random(seed) & 15;
            if (w < 9) a = a + 25; else if (w < 12) a = a + (l == 3 ? 20 : l == 4 ? 9 : 25);
            else if (w < 14) a = $random(seed); else if (w == 14) a = ($random(seed) & 2047) * 25; else l = $random(seed);
            hold(1 + ($random(seed) & 7) + ((w == 3) ? 22 : 0), 0);
        end
        for (k = 0; k < 300; k = k + 1) begin           // a layer opens with its last entry, then comes its first one
            l = 1; a = 25 * (k % 96); hold(7, 0);
            l = 2 + k % 3; a = k % 3 == 0 ? 16'd47975 : k % 3 == 1 ? 16'd10060 : 16'd831; hold(6 + k % 9, 0); a = 0; hold(14, 1); a = 25; hold(14, 1);
        end
        $display("E38 entry: with random addresses: %0d cycles compared, %0d wrong, %0d late", n, bad + wrong, late);
        if (bad + wrong == 0 && late == 0 && q1 == 2377) $display("RESULT: PASS"); else $display("RESULT: FAIL");
        $finish;
    end
endmodule
