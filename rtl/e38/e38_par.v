//============================================================
// e38_par.v   (P2R-E38: exact products of a step in one turn on 25 banks)
//============================================================
// For the comparison: 25 single-port banks of 128 words and 25 multipliers. Place s is
// in bank s mod 25 at row s div 25; the protected weights of a step start in bank m0 of
// row q0 and wrap once. A bank without a word of the step has no clock. One read per step
// leaves two cycles for the word of the entry, two for the read and three for the sum:
//   cycle s+2  the word of the entry is selected
//   edge  s+4  every bank with a word of the step is read, the operands are cleared
//   edge  s+5  the activations of the words are registered; the words arrive before s+6
//   edge  s+9  the 25 products are summed; the register holds the sum until the
//              next step starts
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_par (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          go,
    input  wire [6:0]    q0,
    input  wire [4:0]    m0,
    input  wire [24:0]   mask,
    input  wire [199:0]  v_bus,
    output reg  signed [23:0] sum
);
    localparam integer NB = 25;
    reg [8:1] t;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) t <= 8'd0; else if (go | (|t)) t <= {t[7:1], go};
    wire rd = t[3], ld = t[4], acc = t[8];

    wire [124:0] pre;
    wire [4:0]   cnt;
    e37_count U_COUNT (.mask(mask), .pre(pre), .n(cnt));
    wire            any  = cnt != 5'd0;
    wire [5:0]      stop = {1'b0, m0} + {1'b0, cnt};     // end of the step, counted from bank 0 of row q0
    wire [4:0]      bank [0:24];                         // bank of the weight of lane k, if it is protected
    wire [6:0]      q1 = q0 + 7'd1;
    wire [NB-1:0]   act;
    wire [NB*8-1:0] bq, va;
    wire            op_en, add;
    e38_and U_OPS (.a(rd | ld), .b(any), .y(op_en));
    e38_and U_ADDS (.a(acc), .b(any), .y(add));

    genvar k, b;
    generate
        for (k = 0; k < 25; k = k + 1) begin : LN
            wire [5:0] p = {1'b0, m0} + {1'b0, pre[5*k +: 5]};
            wire [5:0] w = p - 6'd25;
            assign bank[k] = (p >= 6'd25) ? w[4:0] : p[4:0];
        end
        for (b = 0; b < NB; b = b + 1) begin : BANK
            localparam [5:0] B0 = b, B1 = b + 25;
            wire wrap = (m0 > B0[4:0]);
            assign act[b] = wrap ? (stop > B1) : (stop > B0);
            wire req;
            e38_and U_REQ (.a(rd), .b(act[b]), .y(req));
            wire bclk;
`ifdef SYNTHESIS
            wire gck;
            sky130_fd_sc_hd__dlclkp_1 U_BCG (.CLK(clk), .GATE(req), .GCLK(gck));
            e38_pulse U_PULSE (.a(gck), .y(bclk));
`else
            wire bcg_en = clk ? bcg_en : req;
            assign bclk = clk & bcg_en;
`endif
            sram_bank_128x8 U_BANK (.clk(bclk), .csb(1'b0), .addr(wrap ? q1 : q0), .dout(bq[b*8 +: 8]));
            reg [7:0] sel, q;
            integer i;
            always @(*) begin
                sel = 8'd0;
                for (i = 0; i < 25; i = i + 1) sel = sel | (v_bus[i*8 +: 8] & {8{mask[i] & (bank[i] == B0[4:0])}});
            end
            always @(posedge clk) if (op_en) q <= sel & {8{ld}};
            assign va[b*8 +: 8] = q;
        end
    endgenerate

    wire signed [23:0] next;
    e38_dot25 U_DOT (.v(va), .w(bq), .s(next));
    always @(posedge clk)
        if (go) sum <= 24'sd0; else if (add) sum <= next;
`ifndef SYNTHESIS
    // the times that the layout is checked for: two cycles from the word of the entry to the banks and the operands,
    // four from the operands and five from the clock of a bank to the sum
    reg [36:0] h1;
    reg [3:0]  a_op, a_rd;
    always @(posedge clk) begin
        h1 <= {q0, m0, mask};
        a_op <= op_en ? 4'd1 : (a_op != 4'd15) ? a_op + 4'd1 : a_op;
        a_rd <= (rd & any) ? 4'd1 : (a_rd != 4'd15) ? a_rd + 4'd1 : a_rd;
        if (rst_n && (rd | ld) && (h1 !== {q0, m0, mask})) $display("E38: ERROR %0t: the word of the entry used one cycle after it changed", $time);
        if (rst_n && add && (a_op < 4'd4 || a_rd < 4'd5)) $display("E38: ERROR %0t: products added %0d cycles after the operands, %0d after the read", $time, a_op, a_rd);
    end
`endif
endmodule

// 25 products in five groups
module e38_dot25 (input wire [199:0] v, input wire [199:0] w, output wire signed [23:0] s);
    wire signed [18:0] p [0:4];
    genvar g;
    generate for (g = 0; g < 5; g = g + 1) begin : G e38_dot5 U_D (.v(v[g*40 +: 40]), .w(w[g*40 +: 40]), .s(p[g])); end endgenerate
    assign s = p[0] + p[1] + p[2] + p[3] + p[4];
endmodule
module e38_dot5 (input wire [39:0] v, input wire [39:0] w, output reg signed [18:0] s);
    integer j;
    always @(*) begin
        s = 19'sd0;
        for (j = 0; j < 5; j = j + 1) s = s + $signed(v[j*8 +: 8]) * $signed(w[j*8 +: 8]);
    end
endmodule
