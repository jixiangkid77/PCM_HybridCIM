//============================================================
// e36_dpool.v   (P2R-E36: the banked pool behind e36_dptr.v)
//============================================================
// 25 banks of 128 x 8 bit read as in rtl/e10/sram_pool_25bank_2c_cg.v:
// the protected weights of a step lie in consecutive banks from bank m0
// of row q0; lane b takes the bank m0 + (assignment bits below b),
// modulo 25. Two register stages, clock gated as there.
//
// Place  : rtl/e36/
//============================================================
`timescale 1ns/1ps
module e36_dpool #(parameter integer NB = 25)(
    input wire clk, input wire rst_n, input wire go, input wire [6:0] q0, input wire [4:0] m0, input wire [24:0] mask,
    output reg [NB*8-1:0] weight_bus, output reg [NB-1:0] hit_reg_bus);
    wire [4:0] pre [0:NB];
    assign pre[0] = 5'd0;
    wire [4:0] bank [0:NB-1];
    genvar b;
    generate for (b = 0; b < NB; b = b + 1) begin : LN
        assign pre[b+1] = pre[b] + {4'd0, mask[b]};
        wire [5:0] t = {1'b0, m0} + {1'b0, pre[b]};
        wire [5:0] u = t - 6'd25;
        assign bank[b] = (t >= 6'd25) ? u[4:0] : t[4:0];
    end endgenerate
    wire [5:0] stop = {1'b0, m0} + {1'b0, pre[NB]};
    wire [6:0] q1 = q0 + 7'd1;
    wire [NB-1:0] req; wire [NB*8-1:0] bq;
    generate for (b = 0; b < NB; b = b + 1) begin : BANK
        wire wrap = (m0 > b);
        wire act = wrap ? (stop > b + 25) : (stop > b);
        assign req[b] = act & go;
        wire bclk;
`ifdef SYNTHESIS
        sky130_fd_sc_hd__dlclkp_1 U_BCG (.CLK(clk), .GATE(req[b]), .GCLK(bclk));
`else
        wire bcg_en = clk ? bcg_en : req[b];
        assign bclk = clk & bcg_en;
`endif
        sram_bank_128x8 U_BANK (.clk(bclk), .csb(~req[b]), .addr(wrap ? q1 : q0), .dout(bq[b*8 +: 8]));
    end endgenerate
    reg [4:0] sel [0:NB-1]; reg [NB-1:0] hit_s1;
    wire [NB-1:0] h = mask & {NB{go}};
    wire en_sel = |h, en_hit = (|h) | (|hit_s1), en_out = (|hit_s1) | (|hit_reg_bus);
    integer i;
    always @(posedge clk or negedge rst_n) if (!rst_n) for (i = 0; i < NB; i = i + 1) sel[i] <= 0;
        else if (en_sel) for (i = 0; i < NB; i = i + 1) sel[i] <= bank[i];
    always @(posedge clk or negedge rst_n) if (!rst_n) hit_s1 <= 0; else if (en_hit) hit_s1 <= h;
    always @(posedge clk or negedge rst_n) if (!rst_n) begin weight_bus <= 0; hit_reg_bus <= 0; end
        else if (en_out) begin
            for (i = 0; i < NB; i = i + 1) weight_bus[i*8 +: 8] <= hit_s1[i] ? bq[sel[i]*8 +: 8] : 8'd0;
            hit_reg_bus <= hit_s1;
        end
endmodule
