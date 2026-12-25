//============================================================
// e38_macros_sim.v   (P2R-E38: the memory macros of the routed block in simulation)
//============================================================
// The laid-out macros by their names, each around the simulation model of the runs before
// layout: the 400 x 8 bit bank (rtl/e38/tb/e38_banks_sim.v) and the seven ROM macros
// (rtl/e38/tb/e38_rom_sim.v). The contents of either model come from the files on the
// command line; the macros of both models have the same size and pins.
//============================================================
`timescale 1ns/1ps
module sky130_sram_400x8_wpr4 (input wire clk0, csb0, web0, spare_wen0, input wire [8:0] addr0, input wire [8:0] din0, output wire [8:0] dout0);
    e37_bank8 M (.clk(clk0), .csb(csb0), .addr({2'd0, addr0}), .dout(dout0[7:0]));
    assign dout0[8] = 1'b0;
endmodule
`define E38_ROM(K) module e9rom_A_40x2688_w8_r48k``K (input wire clk0, cs0, input wire [8:0] addr0, output wire [39:0] dout0); \
    e9_rom #(.MACRO(K)) M (.clk0(clk0), .cs0(cs0), .addr0(addr0), .dout0(dout0)); endmodule
`E38_ROM(0)
`E38_ROM(1)
`E38_ROM(2)
`E38_ROM(3)
`E38_ROM(4)
`E38_ROM(5)
`E38_ROM(6)
