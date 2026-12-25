//============================================================
// e38_exact.v   (P2R-E38: exact products of a step on eight banks, two cycles for every read and every sum)
//============================================================
// The protected weights of a step, at most 25, lie at consecutive places s0, s0 + 1, ...
// of the SRAM; place s is in bank s mod 8 at row s div 8, so they fill at most
// ceil((7 + 25) / 8) = 4 rows. The PCM result arrives nine cycles after the start of the
// step. The first row is read before the start (rtl/e38/e38_ahead.v), the others one
// after the other; words and activations go into registers at the same edge, so that a
// bank read has two full cycles, the products and their sum have two, and every product
// is formed once. A word may stand at the outputs of a bank for any time before the start:
// while its clock is low after a read, the select and the write enable are held in its
// registers, and word line and sense amplifiers stay on. Cycle s = start of the step (go):
//   edge  s+1+2r   the words of row r and their activations are taken, r = 0..3, and
//                  row r+1 is read: only the banks whose word belongs to the step have a
//                  clock edge
//   edge  s+3+2r   the eight products are added to the sum
//   cycle s+9      the sum is complete (sooner with fewer rows) and is added to the PCM
//                  result; at the end of this cycle it is cleared for the next step
// The activations are stable from cycle s to s+8 (the engines keep them for 13 cycles), s0
// and the assignment bits from two cycles before rd0 to cycle s+8. The enables in which
// s0 or the assignment bits take part end in a gate of their own (rtl/e38/e38_cells.v).
//   LIST = 0: the assignment bits give the lane of every weight: the weight of
//             lane k is at place s0 + (assignment bits below k)
//   LIST = 1: every word carries its lane, {lane[4:0], weight[7:0]}, which selects the
//             activation behind the register of the word
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_exact #(
    parameter integer LIST = 0,
    parameter integer SW   = 12              // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire          rd0,                // reads the first row of the coming step
    input  wire          go,
    input  wire [SW-1:0] s0,
    input  wire [24:0]   mask,               // LIST = 0
    input  wire [4:0]    n,                  // LIST = 1
    input  wire [199:0]  v_bus,
    output wire          run,                // rows are still to be taken
    output wire          last,               // the last row has just been taken
    output reg  signed [23:0] sum
);
    localparam integer NB = 8;
    localparam integer RW = SW - 3;
    localparam integer DW = LIST != 0 ? 13 : 8;

    // turns: t[c] is set in cycle s + c
    reg [9:1] t;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) t <= 9'd0; else if (go | (|t)) t <= {t[8:1], go};
    assign     run  = |t[7:1];
    assign     last = t[7];
    wire [1:0] r    = {t[2] | t[4], go | t[4]};          // the row that is read
    wire       rd   = rd0 | go | t[2] | t[4];
    wire [1:0] rl   = {t[4] | t[6], t[2] | t[6]};        // the row that is taken
    wire       ld   = go | t[2] | t[4] | t[6];
    wire       acc  = t[2] | t[4] | t[6] | t[8];
    wire [1:0] ra   = {t[6] | t[8], t[4] | t[8]};        // the row that is added

    wire [2:0] off = s0[2:0];
    wire [4:0] cnt;
    wire [4:0] place [0:24];                             // of the lanes, counted from bank 0 of the first row
    genvar k, b;
    generate
        if (LIST == 0) begin : g_map
            wire [124:0] pre;
            e37_count U_COUNT (.mask(mask), .pre(pre), .n(cnt));
            for (k = 0; k < 25; k = k + 1) begin : LN
                assign place[k] = {2'd0, off} + pre[5*k +: 5];
            end
        end else begin : g_list
            assign cnt = n;
            for (k = 0; k < 25; k = k + 1) begin : LN
                assign place[k] = 5'd0;
            end
        end
    endgenerate
    wire [5:0] stop = {3'd0, off} + {1'b0, cnt};
    wire [3:0] has  = {stop > 6'd24, stop > 6'd16, stop > 6'd8, cnt != 5'd0};       // the row holds weights of the step

    reg  [RW-1:0]    row_n;                              // the row after the one read last
    wire [RW-1:0]    row = rd0 ? s0[SW-1:3] : row_n;
    wire             take, next_row, add;
    e38_and U_ROW  (.a(rd),  .b(has[r]),  .y(next_row));
    e38_and U_TAKE (.a(ld),  .b(has[rl]), .y(take));
    e38_and U_ADDS (.a(acc), .b(has[ra]), .y(add));
    always @(posedge clk) if (next_row) row_n <= row + 1'b1;
    wire [NB*DW-1:0] bq;
    reg  [NB*DW-1:0] w;                                  // the words of the row taken last
    wire [NB*8-1:0]  va, wa;
    always @(posedge clk) if (take) w <= bq;

    generate
        for (b = 0; b < NB; b = b + 1) begin : BANK
            wire [4:0] x = {r, 3'b000} + b;
            wire act = ({1'b0, x} < stop) && ((r != 2'd0) || (x[2:0] >= off));
            wire req;
            e38_and U_REQ (.a(rd), .b(act), .y(req));
            wire bclk;
`ifdef SYNTHESIS
            wire gck;
            sky130_fd_sc_hd__dlclkp_1 U_BCG (.CLK(clk), .GATE(req), .GCLK(gck));
            e38_pulse U_PULSE (.a(gck), .y(bclk));
`else
            wire bcg_en = clk ? bcg_en : req;        // the behaviour of the cell: a latch open while clk is low, and an AND
            assign bclk = clk & bcg_en;
`endif
            assign wa[b*8 +: 8] = w[b*DW +: 8];
            wire [4:0] y = {rl, 3'b000} + b;
            if (LIST == 0) begin : g_m
                e37_bank8 U_BANK (.clk(bclk), .csb(1'b0), .addr({{(11-RW){1'b0}}, row}), .dout(bq[b*DW +: DW]));
                reg [7:0] sel, q;
                integer i;
                always @(*) begin
                    sel = 8'd0;
                    for (i = 0; i < 25; i = i + 1) sel = sel | (v_bus[i*8 +: 8] & {8{mask[i] & (place[i] == y)}});
                end
                always @(posedge clk) if (take) q <= sel;
                assign va[b*8 +: 8] = q;
            end else begin : g_l
                e37_bank13 U_BANK (.clk(bclk), .csb(1'b0), .addr({{(11-RW){1'b0}}, row}), .dout(bq[b*DW +: DW]));
                wire mine = ({1'b0, y} < stop) && ((rl != 2'd0) || (y[2:0] >= off));
                reg on;                                  // cleared after the last sum: v_bus changes before the next step
                always @(posedge clk) if (take | t[8]) on <= mine & ~t[8];
                assign va[b*8 +: 8] = v_bus[w[b*DW+8 +: 5]*8 +: 8] & {8{on}};
            end
        end
    endgenerate

    wire signed [23:0] next;
    e38_mac U_MAC (.v(va), .w(wa), .sum(sum), .next(next));
    always @(posedge clk)
        if (!rst_n | t[9]) sum <= 24'sd0; else if (add) sum <= next;

`ifndef SYNTHESIS
    // the times that the layout is checked for: two cycles from s0 and the assignment bits to any use, from the words, the
    // operands and the sum to the next sum, and from the activations of the list to the sum
    reg [SW+29:0] h1;
    wire [SW+29:0] h0 = {s0, mask, n};
    reg [199:0]   v1;
    reg [1:0]     a_w, a_s;
    always @(posedge clk) begin
        h1 <= h0; v1 <= v_bus;
        a_w <= (take | (LIST != 0 && t[8])) ? 2'd1 : (a_w != 2'd3) ? a_w + 2'd1 : a_w;
        a_s <= (t[9] | add) ? 2'd1 : (a_s != 2'd3) ? a_s + 2'd1 : a_s;
        if (rst_n && add && (a_w < 2'd2 || a_s < 2'd2)) $display("E38: ERROR %0t: products added %0d cycles after the words, %0d after the last sum", $time, a_w, a_s);
        if (rst_n && LIST != 0 && add && (v1 !== v_bus)) $display("E38: ERROR %0t: activations used in the cycle in which they changed", $time);
        if (rst_n && (rd | ld | acc) && (h1 !== h0)) $display("E38: ERROR %0t: s0 or assignment bits used one cycle after they changed", $time);
        if (rst_n && rd0 && (run | ld)) $display("E38: ERROR %0t: first row read while a step runs", $time);
    end
`endif
endmodule
