//============================================================
// tb_e36_prot.v   (P2R-E36: stand-alone bench of the protected path)
//============================================================
// Drives one design of the protected path (E36_TOP: e36_map_top,
// e36_dmap_top or e36_list_top, RTL or synthesised) with the inputs of a
// full inference (rtl/e36/tb/e36_trace.v) cycle by cycle and checks
//   - the start pulse passes in the same cycle as in the accelerator;
//   - the sum of the exact products, three cycles later, equals that of
//     the accelerator for each of the 16,684 steps.
// +stim=<prefix> +cfg=<layer_config.hex> +e9_rom=<ROM image>
// +pool=<prefix> or +list=<prefix> of the bank contents
// +vcd=<file> writes the waveform of DUT from the first cycle to the end.
//============================================================
`timescale 1ns/1ps
`ifndef E36_TOP
 `define E36_TOP e36_list_top
`endif
module tb_e36_prot;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg          sreq = 0, sgo = 0;
    reg  [2:0]   layer = 0;
    reg  [199:0] v = 0;
    reg  [399:0] addr = 0;
    reg  [31:0]  cfg [0:9];
    wire [15:0] sb = layer < 5 ? cfg[layer][15:0] : 16'd0,     ss = layer < 5 ? cfg[layer][31:16] : 16'd0;
    wire [15:0] pb = layer < 5 ? cfg[layer + 5][15:0] : 16'd0, ps = layer < 5 ? cfg[layer + 5][31:16] : 16'd0;
    wire go, stall;
    wire signed [23:0] sum;
    `E36_TOP DUT (.clk(clk), .rst_n(rst_n), .layer_id(layer), .orig_addr_bus(addr), .start_req(sreq), .v_bus(v),
                  .sram_base(sb), .sram_size(ss), .pcm_base(pb), .pcm_size(ps), .start_go(go), .stall(stall), .sum(sum));
    reg [8*200-1:0] pre, f;
    integer fi, fs, r, c = 0, nc, nc_s, chk = 0, bad = 0, badgo = 0, ngo = 0, nstall = 0, ncyc = 0;
    reg nreq, ngof; reg [2:0] nl; reg [199:0] nv; reg [399:0] na; reg [23:0] es;
    reg more = 1, mores = 1;
    integer stopc;
    task nxt;  begin r = $fscanf(fi, "%d %b %b %d %h %h", nc, nreq, ngof, nl, nv, na); if (r != 6) more = 0; end endtask
    task nxts; begin r = $fscanf(fs, "%d %h", nc_s, es); if (r != 2) mores = 0; end endtask
    initial begin
        if (!$value$plusargs("stim=%s", pre)) $finish;
        $sformat(f, "%0s_in.txt", pre);  fi = $fopen(f, "r");
        $sformat(f, "%0s_sum.txt", pre); fs = $fopen(f, "r");
        if ($value$plusargs("cfg=%s", f)) $readmemh(f, cfg);
        nxt; nxts;
        repeat (20) @(posedge clk);
        #1 rst_n = 1;
        repeat (40) @(posedge clk);
        if ($value$plusargs("vcd=%s", f)) begin $dumpfile(f); $dumpvars(`E36_DUMP, DUT); end
        if (!$value$plusargs("stop=%d", stopc)) stopc = 1000000000;
        while ((more || mores) && c < stopc) begin
            #1;
            if (more && nc == c) begin sreq = nreq; sgo = ngof; layer = nl; v = nv; addr = na; nxt; end
            @(negedge clk);
            if (go !== sgo) badgo = badgo + 1;
            if (go) ngo = ngo + 1;
            if (stall) nstall = nstall + 1;
            if (mores && nc_s == c) begin
                chk = chk + 1;
                if (sum !== es) begin bad = bad + 1; if (bad < 6) $display("cycle %0d: sum %h, expected %h", c, sum, es); end
                nxts;
            end
            @(posedge clk);
            c = c + 1;
        end
        $display("E36: %0d cycles, %0d starts (%0d cycles with a different start), %0d stalls, %0d sums checked, %0d wrong", c, ngo, badgo, nstall, chk, bad);
        if (bad == 0 && badgo == 0 && nstall == 0 && chk == 16684) $display("RESULT: PASS");
        else $display("RESULT: FAIL");
        $finish;
    end
endmodule
