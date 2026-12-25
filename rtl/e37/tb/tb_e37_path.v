//============================================================
// tb_e37_path.v   (P2R-E37: stand-alone bench of a protection path)
//============================================================
// Drives one design (E37_TOP: e37_map_top, e37_list_top or e37_par_top, RTL or synthesised)
// cycle by cycle with the inputs of a full inference and with the PCM partial sum
// that belongs to the allocation, and checks
//   - the start passes in the same cycle as in the accelerator, without a stall;
//   - every result, ten cycles after its start, is that of the accelerator
//     (16,684 steps), and no other cycle is marked valid.
// +stim=<prefix> (scripts/e37/e37_tools.py stim) +base=<first places of the layers>
// +e9_rom=<ROM image> +bank8=<prefix>, +bank13=<prefix> or +pool=<prefix>
// +vcd=<file> writes the waveform of DUT over the whole inference.
//============================================================
`timescale 1ns/1ps
`ifndef E37_TOP
 `define E37_TOP e37_map_top
`endif
`ifndef E37_DUMP
 `define E37_DUMP 0
`endif
`ifndef E37_IN                                   // the inputs change this many ns after the clock edge
 `define E37_IN 1
`endif
module tb_e37_path;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg          sreq = 0, sgo = 0, pv = 0;
    reg  [2:0]   layer = 0;
    reg  [199:0] v = 0;
    reg  [15:0]  a0 = 0;
    reg  [23:0]  pcm = 0;
    reg  [15:0]  bs [0:7];
    wire go, stall, rv;
    wire signed [23:0] res;
    `E37_TOP DUT (.clk(clk), .rst_n(rst_n), .layer_id(layer), .a0(a0), .start_req(sreq), .v_bus(v), .base(bs[layer]),
                  .pcm_partial(pcm), .pcm_valid(pv), .start_go(go), .stall(stall), .mac_result(res), .result_valid(rv));
    reg [8*200-1:0] pre, f;
    integer fi, fr, r, i, c = 0, nc, nr, chk = 0, bad = 0, badgo = 0, ngo = 0, nstall = 0, extra = 0;
    reg nq, ng, np; reg [2:0] nl; reg [199:0] nv; reg [15:0] na; reg [23:0] nm, er;
    reg more = 1, morer = 1;
`ifdef E37_NB                                    // RTL: words read in the banks (E37_NB banks)
    integer nread = 0, j;
    wire [`E37_NB-1:0] req;
    genvar g;
    generate for (g = 0; g < `E37_NB; g = g + 1) begin : CNT assign req[g] = DUT.U_EXACT.BANK[g].req; end endgenerate
    always @(posedge clk) for (j = 0; j < `E37_NB; j = j + 1) if (req[j] === 1'b1) nread = nread + 1;
`endif
    task nxt;  begin r = $fscanf(fi, "%d %b %b %d %h %h %b %h", nc, nq, ng, nl, nv, na, np, nm); if (r != 8) more = 0; end endtask
    task nxtr; begin r = $fscanf(fr, "%d %h", nr, er); if (r != 2) morer = 0; end endtask
    initial begin
        for (i = 0; i < 8; i = i + 1) bs[i] = 16'd0;
        if (!$value$plusargs("stim=%s", pre)) $finish;
        $sformat(f, "%0s_in.txt", pre);  fi = $fopen(f, "r");
        $sformat(f, "%0s_res.txt", pre); fr = $fopen(f, "r");
        if ($value$plusargs("base=%s", f)) $readmemh(f, bs, 0, 4);
        nxt; nxtr;
        repeat (20) @(posedge clk);
        #(`E37_IN) rst_n = 1;
        repeat (40) @(posedge clk);
        if ($value$plusargs("vcd=%s", f)) begin $dumpfile(f); $dumpvars(`E37_DUMP, DUT); end
        while (more || morer) begin
            #(`E37_IN);
            if (more && nc == c) begin sreq = nq; sgo = ng; layer = nl; v = nv; a0 = na; pv = np; pcm = nm; nxt; end
            @(negedge clk);
`ifdef E37_CHECK                                 // netlist with delays: the results are looked at this many ns later
            #(`E37_CHECK);
`endif
            if (go !== sgo) badgo = badgo + 1;
            if (go) ngo = ngo + 1;
            if (stall) nstall = nstall + 1;
            if (morer && nr == c) begin
                chk = chk + 1;
                if (rv !== 1'b1 || res !== er) begin bad = bad + 1; if (bad < 6) $display("cycle %0d: result %h, expected %h", c, res, er); end
                nxtr;
            end else if (rv !== 1'b0) extra = extra + 1;
            @(posedge clk);
            c = c + 1;
        end
        $display("E37: %0d cycles, %0d starts (%0d cycles with a different start), %0d stalls, %0d results checked, %0d wrong, %0d extra valid cycles",
                 c, ngo, badgo, nstall, chk, bad, extra);
`ifdef E37_NB
        $display("E37: %0d words read in the banks, ROM: %0d lookup and %0d parking reads", nread, DUT.U_LOC.n_lookup_reads, DUT.U_LOC.n_park_reads);
`endif
        if (bad == 0 && badgo == 0 && nstall == 0 && extra == 0 && chk == 16684) $display("RESULT: PASS");
        else $display("RESULT: FAIL");
        $finish;
    end
endmodule
