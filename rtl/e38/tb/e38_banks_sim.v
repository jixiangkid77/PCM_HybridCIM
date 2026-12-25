//============================================================
// e38_banks_sim.v   (P2R-E38: simulation models of the eight SRAM banks)
//============================================================
// Read as rtl/e10/sram_bank_128x8.v: address latched on the clock edge with
// csb = 0, word on dout; here the word appears T_ACC after the edge and dout is
// inverted, or with +unknown (four-state simulator) x, until then, so a design that
// takes the word too early gives wrong sums. T_ACC is above the largest measured
// access time of the banks (reports/e38/bank, e37/bank). With +power, for the power runs, the
// outputs move as in the post-layout simulation at tt: they return to zero T_ZERO
// after the edge of a read, when the sense amplifiers are precharged, and the word
// appears T_READ after it. The bank number is taken from the
// instance path (BANK[b] in the RTL, BANK_b_ in the netlist); contents from
// <prefix>_<b>.hex (+bank8=, +bank13=).
//============================================================
`timescale 1ns/1ps
module e37_bank #(parameter integer DW = 8, parameter real T_ACC = 19.0, parameter real T_ZERO = 1.5, parameter real T_READ = 9.3) (
    input wire clk, input wire csb, input wire [10:0] addr, output reg [DW-1:0] dout);
    /*verilator tracing_off*/
    reg [DW-1:0] mem [0:2047];
    reg [DW-1:0] w;
    string path, pre, f;
    integer i, b;
    integer n = 0;
    realtime t0 = -100;
    reg real_outputs, unknown;
    initial begin
        for (i = 0; i < 2048; i = i + 1) mem[i] = 0;
        dout = 0; w = 0;
        real_outputs = $test$plusargs("power"); unknown = $test$plusargs("unknown");
        $sformat(path, "%m");
        b = -1;
        for (i = 0; i + 5 < path.len(); i = i + 1)
            if (path.substr(i, i + 4) == "BANK[" || path.substr(i, i + 4) == "BANK_") b = path[i + 5] - 48;
        if (b < 0 || b > 7) begin $display("bank %s: no number", path); $finish; end
        if (DW == 8) i = $value$plusargs("bank8=%s", pre); else i = $value$plusargs("bank13=%s", pre);
        $sformat(f, "%s_%0d.hex", pre, b);
        #2 $readmemh(f, mem);
    end
    always @(posedge clk) if (!csb) begin
        w = mem[addr]; n = n + 1;
        if ($realtime - t0 < 15.0 && $realtime > 100.0) $display("E38: ERROR %0t: bank %0d read again after one cycle", $time, b);
        t0 = $realtime;
        if (real_outputs) begin
            dout <= #(T_ZERO) 0;
            dout <= #(T_READ) w;
        end else begin
            dout <= unknown ? {DW{1'bx}} : ~w;
            dout <= #(T_ACC) w;
        end
    end
endmodule
module e37_bank8 (input wire clk, input wire csb, input wire [10:0] addr, output wire [7:0] dout);
    e37_bank #(.DW(8)) B (.clk(clk), .csb(csb), .addr(addr), .dout(dout));
endmodule
module e37_bank13 (input wire clk, input wire csb, input wire [10:0] addr, output wire [12:0] dout);
    e37_bank #(.DW(13)) B (.clk(clk), .csb(csb), .addr(addr), .dout(dout));
endmodule
