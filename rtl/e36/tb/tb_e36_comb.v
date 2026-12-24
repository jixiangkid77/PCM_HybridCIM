// drives a combiner with the recorded inputs and compares every result (P2R-E36)
`timescale 1ns/1ps
module tb_e36_comb;
    reg clk = 0, rst_n = 0; always #5 clk = ~clk;
    reg start = 0, pv = 0; reg [23:0] s = 0, p = 0; wire [23:0] r; wire rv;
    `COMB DUT (.clk(clk), .rst_n(rst_n), .start(start), .sram_partial(s), .pcm_partial(p), .pcm_valid(pv), .mac_result(r), .result_valid(rv));
    integer fi, fr, c = 0, nc, rc, k, chk = 0, bad = 0, extra = 0; reg ns, np, more = 1, mr = 1; reg [23:0] a, b, er; reg [8*200-1:0] f;
    initial begin
        if ($value$plusargs("in=%s", f)) fi = $fopen(f, "r"); if ($value$plusargs("res=%s", f)) fr = $fopen(f, "r");
        k = $fscanf(fi, "%d %b %b %h %h", nc, ns, np, a, b); k = $fscanf(fr, "%d %h", rc, er);
        repeat (20) @(posedge clk); #1 rst_n = 1; repeat (20) @(posedge clk);
        if ($value$plusargs("vcd=%s", f)) begin $dumpfile(f); $dumpvars(0, DUT); end
        while (more || mr) begin
            #1; if (more && nc == c) begin start = ns; pv = np; s = a; p = b; if ($fscanf(fi, "%d %b %b %h %h", nc, ns, np, a, b) != 5) more = 0; end
            @(negedge clk);
            if (mr && rc == c) begin chk = chk + 1; if (!rv || r !== er) bad = bad + 1; if ($fscanf(fr, "%d %h", rc, er) != 2) mr = 0; end
            else if (rv) extra = extra + 1;
            @(posedge clk); c = c + 1;
        end
        $display("combiner: %0d cycles, %0d results, %0d wrong, %0d extra valid cycles", c, chk, bad, extra); $finish;
    end
endmodule
