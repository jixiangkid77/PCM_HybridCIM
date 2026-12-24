//============================================================
// e36_trace.v   (P2R-E36: inputs of the protected path during one inference)
//============================================================
// Bound into the full-inference testbench (rtl/e9/tb/tb_e34_full_inference.v).
// It only observes. From the clock edge that samples the start pulse to the end of
// the run it writes one line for every cycle in which an input of the protected
// path differs from the cycle before:
//   cycle start layer v_bus(200 bit) orig_addr_bus(400 bit)
// and one line "S cycle sum" for every result of the exact path (three cycles after
// each datapath start). scripts/e36/e36_tools.py turns it into the stimulus of the
// stand-alone bench rtl/e36/tb/tb_e36_prot.v.
//============================================================
`timescale 1ns/1ps
`define TBX tb_e34_full_inference
`define IMX tb_e34_full_inference.DUT.u_imc
module e36_trace;
    integer fd = 0, n = 0;
    reg [8*256-1:0] fname;
    reg [605:0] prev = 606'bx;
    wire [605:0] now = {`IMX.start_req, `IMX.start_internal, 1'b0, `IMX.layer_id, `IMX.v_bus, `IMX.orig_addr_bus};
    reg [2:0] sh = 0;
    initial if ($value$plusargs("e36_trace=%s", fname)) fd = $fopen(fname, "w");
    always @(negedge `TBX.clk) if (fd != 0 && (`TBX.start || `TBX.started_flag)) begin
        if (now !== prev) begin
            $fdisplay(fd, "%0d %0d%0d %0d %050h %0100h", n, `IMX.start_req, `IMX.start_internal, `IMX.layer_id, `IMX.v_bus, `IMX.orig_addr_bus);
            prev = now;
        end
        if (sh[2]) $fdisplay(fd, "S %0d %06h", n, `IMX.sram_partial_w);
        sh = {sh[1:0], `IMX.start_internal};
        n = n + 1;
    end
    final if (fd != 0) begin $fdisplay(fd, "# cycles %0d done_cycle %0d", n, `TBX.done_cycle); $fclose(fd); end
endmodule
bind tb_e34_full_inference e36_trace U_E36_TRACE ();
