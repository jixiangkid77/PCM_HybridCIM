//============================================================
// tb_e38_order.v   (P2R-E38: the whole path with entries in any order)
//============================================================
// One design (E38_TOP: e38_map_top, e38_list_top or e38_par_top) with 60,000 steps (+steps) whose
// entry is the next one of a fully connected layer, the one of the step before, one of the
// last sixteen or a random entry of any layer, with random activations and PCM partial
// sums. The start is requested 1 to 12 cycles after the change (0 to 24 more in one of
// eight steps) and stays pending until it passes; the address changes again 13 to 32 cycles
// after the start, so that it also changes while the first row of the entry expected next
// is being read. In one of 32 steps one to three other addresses come first, each held for
// 28 to 59 cycles without a start; the last of them may be the last entry of a fully
// connected layer and the step then its first one, as when an inference opens a layer.
// Checked in every step: the result, ten cycles after the start, against the sum formed here from the image of the address map, the first places of
// the layers and the contents of the eight banks (+ref_rom, +base, +ref_bank8), which hold
// the same weights for every design.
//============================================================
`timescale 1ns/1ps
`ifndef E38_TOP
 `define E38_TOP e38_map_top
`endif
`ifndef E37_CW
 `define E37_CW 12
`endif
module tb_e38_order;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg  [2:0]   l = 0;
    reg  [15:0]  a = 0;
    reg          req = 0, pv = 0;
    reg  [199:0] v = 0;
    reg  [23:0]  pcm = 0;
    wire         go, stall, rv;
    wire signed [23:0] res;
    reg  [15:0]  bs [0:7];
    reg  [39:0]  img [0:2687];
    reg  [7:0]   mem [0:8*2048-1];
    reg  [7:0]   one [0:2047];
    `E38_TOP DUT (.clk(clk), .rst_n(rst_n), .layer_id(l), .a0(a), .start_req(req), .v_bus(v), .base(bs[l]), .pcm_partial(pcm), .pcm_valid(pv),
                  .start_go(go), .stall(stall), .mac_result(res), .result_valid(rv));
    reg [8*200-1:0] f, g;
    reg [39:0] w;
    reg signed [23:0] ex;
    integer h [0:15];
    integer steps, i, k, r, c, s, n = 0, bad = 0, held = 0, late = 0, extra = 0, skipped = 0, opened = 0, waits = 0, e = 0, k0;
    reg [31:0] x = 32'd2463534242;                       // xorshift generator, the same sequence in every simulator
    function [31:0] rnd(input integer unused); begin x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5); rnd = {x[7:0], x[31:8]}; end endfunction
    integer g1, g2;
    task goto_entry(input integer q);                    // layer and lane-0 address of entry q
        begin
            if (q < 6)         begin l = 0; a = 25 * q; end
            else if (q < 102)  begin l = 1; a = 25 * (q - 6); end
            else if (q < 2022) begin l = 2; a = ((q - 102) / 16) * 400 + ((q - 102) % 16) * 25; end
            else if (q < 2442) begin l = 3; a = ((q - 2022) / 5) * 120 + ((q - 2022) % 5) * 25; end
            else               begin l = 4; a = ((q - 2442) / 4) * 84 + ((q - 2442) % 4) * 25; end
        end
    endtask
    initial begin
        for (k = 0; k < 8; k = k + 1) bs[k] = 0;
        for (k = 0; k < 16; k = k + 1) h[k] = 0;
        if (!$value$plusargs("steps=%d", steps)) steps = 60000;
        if ($value$plusargs("base=%s", f)) $readmemh(f, bs, 0, 4);
        if ($value$plusargs("ref_rom=%s", f)) $readmemh(f, img);
        if ($value$plusargs("ref_bank8=%s", f)) for (k = 0; k < 8; k = k + 1) begin
            for (i = 0; i < 2048; i = i + 1) one[i] = 0;
            $sformat(g, "%0s_%0d.hex", f, k);
            $readmemh(g, one);
            for (i = 0; i < 2048; i = i + 1) mem[8 * i + k] = one[i];
        end
        repeat (20) @(posedge clk);
        #1 rst_n = 1;
        for (k = 0; k < steps; k = k + 1) begin
            g1 = rnd(0);
            if ((g1 & 31) == 5) for (c = 0; c <= ((g1 >> 5) % 3); c = c + 1) begin       // addresses without a start
                goto_entry((rnd(0) & 32'h7fffffff) % 2482);
                repeat (28 + ((g1 >> 8) & 31)) @(posedge clk);
                #1 skipped = skipped + 1;
            end
            k0 = -1;
            if ((g1 & 31) == 9) begin
                c = (g1 >> 5) % 3;
                goto_entry(c == 0 ? 2021 : c == 1 ? 2441 : 2481); k0 = c == 0 ? 102 : c == 1 ? 2022 : 2442;
                repeat (40 + ((g1 >> 8) & 31)) @(posedge clk);
                #1 opened = opened + 1;
            end
            r = rnd(0) & 15; i = rnd(0) & 32'h7fffffff;
            if (r < 6) e = (e + 1) % 2482; else if (r < 8) e = e; else if (r < 11) e = h[i & 15]; else e = i % 2482;
            if (k0 >= 0) e = k0;
            h[k & 15] = e;
            goto_entry(e);
            for (i = 0; i < 25; i = i + 1) v[8*i +: 8] = rnd(0);
            w = ~img[(e / 383) * 384 + e % 383];
            s = bs[l] + w[25 +: `E37_CW];
            ex = 0;
            for (i = 0; i < 25; i = i + 1) if (w[i]) begin ex = ex + $signed(v[8*i +: 8]) * $signed(mem[s]); s = s + 1; end
            g1 = rnd(0); g2 = rnd(0);
            repeat (1 + ((g1 & 3) ? 0 : ((g1 >> 4) & 11)) + ((g2 & 7) ? 0 : ((g2 >> 4) & 24))) @(posedge clk);
            #1 req = 1; c = 0;
            @(negedge clk);
            while (!go && c < 200) begin @(posedge clk); #1 req = 0; @(negedge clk); if (rv !== 1'b0) extra = extra + 1; c = c + 1; end
            if (c > 0) held = held + 1;
            if (c > 0 && k0 >= 0) waits = waits + 1;
            if (c >= 200) late = late + 1;
            @(posedge clk); #1 req = 0;                  // cycle s + 1
            repeat (8) @(posedge clk); #1 pcm = rnd(0); pv = 1;      // cycle s + 9
            @(posedge clk); #1 pv = 0;
            @(negedge clk);
            n = n + 1;
            if (rv !== 1'b1 || res !== ex + $signed(pcm)) begin bad = bad + 1; if (bad < 5) $display("E38 order: step %0d entry %0d: %h, expected %h", k, e, res, ex + $signed(pcm)); end
            g1 = rnd(0);
            repeat (3 + ((g1 & 3) ? 0 : ((g1 >> 4) & 19))) @(posedge clk); #1;           // cycle s + 13 at the earliest
        end
        $display("E38 order: %0d steps in any order and %0d addresses without a start, %0d steps held for a word or a row, %0d never started, %0d wrong results, %0d extra valid cycles; %0d steps after the last entry of a layer, %0d of them held",
                 n, skipped, held, late, bad, extra, opened, waits);
        if (bad == 0 && late == 0 && extra == 0) $display("RESULT: PASS"); else $display("RESULT: FAIL");
        $finish;
    end
endmodule
