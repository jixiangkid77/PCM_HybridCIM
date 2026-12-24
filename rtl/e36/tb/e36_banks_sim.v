//============================================================
// e36_banks_sim.v   (P2R-E36: simulation models of the SRAM banks)
//============================================================
// 128 words of 8 bit (address map) and of 13 bit (list), read as
// rtl/e10/sram_bank_128x8.v: address latched on the clock edge with
// csb = 0, word on dout. The bank number is taken from the instance
// path (BANK[b] in the RTL, BANK_b_ in the netlist); the
// contents come from <prefix>_<bb>.hex (+pool= or +list=). With +power the
// outputs return to zero 1.5 ns after the edge of a read and the word appears
// 9.3 ns after it, as in the post-layout simulation at tt (P2R-E37).
//============================================================
`timescale 1ns/1ps
module e36_bank #(parameter integer DW = 8) (
    input wire clk, input wire csb, input wire [6:0] addr, output reg [DW-1:0] dout);
    reg [DW-1:0] mem [0:127];
    string path, pre, f, s;
    integer i, b;
    reg real_outputs;
    initial begin
        real_outputs = $test$plusargs("power");
        for (i = 0; i < 128; i = i + 1) mem[i] = 0;
        dout = 0;
        $sformat(path, "%m");
        b = -1;
        for (i = 0; i + 6 < path.len(); i = i + 1)
            if (path.substr(i, i + 4) == "BANK[" || path.substr(i, i + 4) == "BANK_") begin
                b = path[i + 5] - 48;
                if (path[i + 6] >= 8'd48 && path[i + 6] <= 8'd57) b = 10 * b + path[i + 6] - 48;
            end
        if (b < 0 || b > 24) begin $display("bank %s: no number", path); $finish; end
        if (DW == 8) i = $value$plusargs("pool=%s", pre); else i = $value$plusargs("list=%s", pre);
        $sformat(f, "%s_%02d.hex", pre, b);
        #2 $readmemh(f, mem);
    end
    always @(posedge clk) if (!csb) begin
        if (real_outputs) begin
            dout <= #1.5 0;
            dout <= #9.3 mem[addr];
        end else dout <= mem[addr];
    end
endmodule
module sram_bank_128x8 #(parameter integer DEPTH = 128, parameter integer AW = 7, parameter integer DW = 8) (
    input wire clk, input wire csb, input wire [AW-1:0] addr, output wire [DW-1:0] dout);
    e36_bank #(.DW(8)) B (.clk(clk), .csb(csb), .addr(addr), .dout(dout));
endmodule
module sram_bank_128x13 (input wire clk, input wire csb, input wire [6:0] addr, output wire [12:0] dout);
    e36_bank #(.DW(13)) B (.clk(clk), .csb(csb), .addr(addr), .dout(dout));
endmodule
