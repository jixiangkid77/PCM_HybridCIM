//============================================================
// e38_banks25_sim.v   (P2R-E38: simulation model of the 25 SRAM banks of 128 words)
//============================================================
// As rtl/e38/tb/e38_banks_sim.v: the word appears T_ACC after the edge of a read and the
// outputs are inverted until then; with +power they return to zero T_ZERO after the edge
// and the word appears T_READ after it. The bank number is taken from the instance path
// (BANK[b] in the RTL, BANK_b_ in the netlist); contents from <prefix>_<bb>.hex (+pool=).
//============================================================
`timescale 1ns/1ps
module sram_bank_128x8 #(parameter integer DEPTH = 128, parameter integer AW = 7, parameter integer DW = 8,
    parameter real T_ACC = 19.0, parameter real T_ZERO = 1.5, parameter real T_READ = 9.3) (
    input wire clk, input wire csb, input wire [AW-1:0] addr, output reg [DW-1:0] dout);
    /*verilator tracing_off*/
    reg [DW-1:0] mem [0:DEPTH-1];
    reg [DW-1:0] w;
    string path, pre, f;
    integer i, b;
    realtime t0 = -100;
    reg real_outputs;
    initial begin
        for (i = 0; i < DEPTH; i = i + 1) mem[i] = 0;
        dout = 0; w = 0;
        real_outputs = $test$plusargs("power");
        $sformat(path, "%m");
        b = -1;
        for (i = 0; i + 6 < path.len(); i = i + 1)
            if (path.substr(i, i + 4) == "BANK[" || path.substr(i, i + 4) == "BANK_") begin
                b = path[i + 5] - 48;
                if (path[i + 6] >= 8'd48 && path[i + 6] <= 8'd57) b = 10 * b + path[i + 6] - 48;
            end
        if (b < 0 || b > 24) begin $display("bank %s: no number", path); $finish; end
        i = $value$plusargs("pool=%s", pre);
        $sformat(f, "%s_%02d.hex", pre, b);
        #2 $readmemh(f, mem);
    end
    always @(posedge clk) if (!csb) begin
        w = mem[addr];
        if ($realtime - t0 < 15.0 && $realtime > 100.0) $display("E38: ERROR %0t: bank %0d read again after one cycle", $time, b);
        t0 = $realtime;
        if (real_outputs) begin
            dout <= #(T_ZERO) 0;
            dout <= #(T_READ) w;
        end else begin
            dout <= ~w;
            dout <= #(T_ACC) w;
        end
    end
endmodule
