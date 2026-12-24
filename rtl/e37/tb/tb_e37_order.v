//============================================================
// tb_e37_order.v   (P2R-E37: the address-map unit with addresses in any order)
//============================================================
// e37_map with 60,000 lane-0 addresses that are the next entry of a fully connected
// layer, one of the last sixteen entries or a random entry of any layer. The
// start is requested 1 to 12 cycles after the change and stays pending until it
// passes; the address stays 13 cycles more. Checked at every start: the assignment
// bits and the first place against the ROM image (+e9_rom, +base).
//============================================================
`timescale 1ns/1ps
module tb_e37_order;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg  [2:0]  l = 0;
    reg  [15:0] a = 0;
    reg         req = 0;
    wire        go, stall;
    wire [11:0] s0, re;
    wire [24:0] mask;
    wire        rv, rf;
    wire [8:0]  rfl, rd;
    reg  [15:0] bs [0:7];
    reg  [39:0] img [0:2687];
    e37_map DUT (.clk(clk), .rst_n(rst_n), .layer_id(l), .a0(a), .start_req(req), .base(bs[l]), .start_go(go), .stall(stall),
                 .s0(s0), .mask(mask), .n_lookup_reads(), .n_park_reads(), .n_stall_cycles(), .n_starts(), .errors());
    amu_entry REF (.layer_id(l), .a0(a), .v0(rv), .e0(re), .flat0(rfl), .in_dim(rd), .is_fc(rf));
    wire [39:0] w = ~img[(re / 383) * 384 + re % 383];
    reg [8*200-1:0] f;
    integer h [0:15];
    integer k, r, c, n = 0, bad = 0, held = 0, seed = 11, e = 0;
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
        if ($value$plusargs("base=%s", f)) $readmemh(f, bs, 0, 4);
        if ($value$plusargs("e9_rom=%s", f)) $readmemh(f, img);
        repeat (20) @(posedge clk);
        #1 rst_n = 1;
        for (k = 0; k < 60000; k = k + 1) begin
            r = $random(seed) & 15;
            if (r < 7) e = (e + 1) % 2482; else if (r < 11) e = h[$random(seed) & 15]; else e = ($random(seed) & 32'h7fffffff) % 2482;
            h[k & 15] = e;
            goto_entry(e);
            repeat (1 + (($random(seed) & 3) ? 0 : ($random(seed) & 11))) @(posedge clk);
            #1 req = 1; c = 0;
            @(negedge clk);
            while (!go && c < 200) begin @(posedge clk); #1 req = 0; @(negedge clk); c = c + 1; end
            if (c > 0) held = held + 1;
            n = n + 1;
            if (!go || mask !== w[24:0] || s0 !== bs[l][11:0] + w[36:25]) bad = bad + 1;
            @(posedge clk); #1 req = 0;
            repeat (13) @(posedge clk); #1;
        end
        $display("E37 order: %0d starts in any order, %0d held for a ROM read, %0d with a wrong entry", n, held, bad);
        if (bad == 0) $display("RESULT: PASS"); else $display("RESULT: FAIL");
        $finish;
    end
endmodule
