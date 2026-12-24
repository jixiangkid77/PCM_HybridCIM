//============================================================
// e36_pool.v   (P2R-E36: banked list of the protected weights)
//============================================================
// 25 single-port banks of 128 words. Word of 13 bit = {lane[4:0],
// weight[7:0]}: every protected weight carries the lane it belongs to.
// The list of an entry fills consecutive slots, slot s in bank s mod 25,
// row s div 25, so a step reads each bank at most once (as E10.0). Each
// bank has its own multiplier input: the lane of its word picks the
// activation, and no word is moved to its lane.
//   cycle s   : request of the banks (m0, n), row q0 or q0 + 1
//   edge  s+1 : the bank reads (clock gated by its request, as E10.2a)
//   edge  s+2 : {activation of the lane, weight} registered
//   edge  s+3 : sum of the products registered in rtl/src/sram_mac.v
// Timing and gating are those of rtl/e10/sram_pool_25bank_2c_cg.v.
//
// Place  : rtl/e36/
//============================================================
`timescale 1ns/1ps
module e36_pool #(
    parameter integer NB = 25
)(
    input  wire            clk,
    input  wire            rst_n,
    input  wire            go,
    input  wire [6:0]      q0,
    input  wire [4:0]      m0,
    input  wire [4:0]      n,
    input  wire [NB*8-1:0] v_bus,
    output reg  [NB*8-1:0] v_sel,
    output reg  [NB*8-1:0] w_sel,
    output reg  [NB-1:0]   hit
);
    wire [5:0]     stop = {1'b0, m0} + {1'b0, n};      // first slot after the list, in banks from row q0
    wire [6:0]     q1   = q0 + 7'd1;
    wire [NB-1:0]  req;
    wire [NB*13-1:0] bq;
    genvar b;
    generate
        for (b = 0; b < NB; b = b + 1) begin : BANK
            wire       wrap = (m0 > b);                 // this bank belongs to the next row
            wire       act  = wrap ? (stop > b + 25) : (stop > b);
            wire [6:0] row  = wrap ? q1 : q0;
            assign req[b] = act & go;
            wire bclk;
`ifdef SYNTHESIS
            sky130_fd_sc_hd__dlclkp_1 U_BCG (.CLK(clk), .GATE(req[b]), .GCLK(bclk));
`else
            wire bcg_en = clk ? bcg_en : req[b];
            assign bclk = clk & bcg_en;
`endif
            sram_bank_128x13 U_BANK (.clk(bclk), .csb(~req[b]), .addr(row), .dout(bq[b*13 +: 13]));
        end
    endgenerate

    reg  [NB-1:0] req_s1;
    wire en_1 = (|req) | (|req_s1);
    wire en_2 = (|req_s1) | (|hit);
    always @(posedge clk or negedge rst_n)
        if (!rst_n)    req_s1 <= {NB{1'b0}};
        else if (en_1) req_s1 <= req;

    integer i;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            v_sel <= {(NB*8){1'b0}};
            w_sel <= {(NB*8){1'b0}};
            hit   <= {NB{1'b0}};
        end else if (en_2) begin
            for (i = 0; i < NB; i = i + 1) begin
                v_sel[i*8 +: 8] <= req_s1[i] ? v_bus[bq[i*13+8 +: 5]*8 +: 8] : 8'd0;
                w_sel[i*8 +: 8] <= req_s1[i] ? bq[i*13 +: 8] : 8'd0;
            end
            hit <= req_s1;
        end
    end
endmodule
