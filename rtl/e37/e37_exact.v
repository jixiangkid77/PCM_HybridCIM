//============================================================
// e37_exact.v   (P2R-E37: exact products of a step in up to four turns on eight banks)
//============================================================
// The protected weights of a step, at most 25, lie at consecutive places
// s0, s0 + 1, ... of the SRAM. Place s is in bank s mod 8 at row s div 8, so
// they fill at most ceil((7 + 25) / 8) = 4 rows. The PCM result of a step
// arrives nine cycles after its start, and a bank read takes two cycles, so
// eight single-port banks and eight multipliers serve the step in turn, one
// row every two cycles; one register collects the sum and holds it until the
// PCM result arrives. Cycle s = start of the step (go):
//   edge  s+1+2r  row r is read, r = 0..3: each bank only if its word belongs to
//                 the step; the operand registers of the activations are cleared
//   edge  s+2+2r  the activations of the words of row r are registered
//   edge  s+3+2r  the eight products are added to the sum
//   cycle s+9     the sum is complete (sooner with fewer rows)
// After the edge of a read the outputs of a bank go to zero and then to the new
// word. With the operands at zero until the word has arrived, the multipliers
// form each product once and never that of a new activation and an old word.
// Activations and address are stable for the whole step (13 cycles).
//   LIST = 0: the assignment bits give the lane of every weight: the weight of
//             lane k is at place s0 + (assignment bits below k)
//   LIST = 1: every word carries its lane, {lane[4:0], weight[7:0]}
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_exact #(
    parameter integer LIST = 0,
    parameter integer SW   = 12              // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire          go,
    input  wire [SW-1:0] s0,
    input  wire [24:0]   mask,               // LIST = 0
    input  wire [4:0]    n,                  // LIST = 1
    input  wire [199:0]  v_bus,
    output reg  signed [23:0] sum
);
    localparam integer NB = 8;
    localparam integer RW = SW - 3;
    localparam integer DW = LIST != 0 ? 13 : 8;

    // turns: t[c] is set in cycle s + c
    reg [8:1] t;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) t <= 8'd0; else if (go | (|t)) t <= {t[7:1], go};
    wire       rd  = go | t[2] | t[4] | t[6];            // row r is read at the end of this cycle
    wire [1:0] r   = {t[4] | t[6], t[2] | t[6]};
    wire       ld  = t[1] | t[3] | t[5] | t[7];          // the activations of the row read last are registered
    wire [1:0] rl  = {t[5] | t[7], t[3] | t[7]};
    wire       acc = t[2] | t[4] | t[6] | t[8];

    // places of the lanes and end of the step, counted from bank 0 of the first row
    wire [2:0] off = s0[2:0];
    wire [4:0] cnt;
    wire [4:0] place [0:24];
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

    reg  [RW-1:0]    row_n;                              // the row after the one read last
    wire [RW-1:0]    row = go ? s0[SW-1:3] : row_n;
    wire [NB-1:0]    act;
    wire             any = |act;                         // the row holds weights of the step
    reg              rv;                                 // the row read last does
    wire [NB*DW-1:0] bq;
    wire [NB*8-1:0]  va;
    always @(posedge clk) if (rd & any) row_n <= row + 1'b1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) rv <= 1'b0; else if (rd) rv <= any;
    wire op_en = (rd & any) | (ld & rv);                 // clear with the read, load one cycle later

    generate
        for (b = 0; b < NB; b = b + 1) begin : BANK
            wire [4:0] x = {r, 3'b000} + b;
            assign act[b] = ({1'b0, x} < stop) && ((r != 2'd0) || (x[2:0] >= off));
            wire req = act[b] & rd;
            wire bclk;
`ifdef SYNTHESIS
            sky130_fd_sc_hd__dlclkp_1 U_BCG (.CLK(clk), .GATE(req), .GCLK(bclk));
`else
            wire bcg_en = clk ? bcg_en : req;        // the behaviour of the cell: a latch open while clk is low, and an AND
            assign bclk = clk & bcg_en;
`endif
            if (LIST == 0) begin : g_m
                e37_bank8 U_BANK (.clk(bclk), .csb(~req), .addr({{(11-RW){1'b0}}, row}), .dout(bq[b*DW +: DW]));
                wire [4:0] y = {rl, 3'b000} + b;
                reg [7:0] sel, q;
                integer i;
                always @(*) begin
                    sel = 8'd0;
                    for (i = 0; i < 25; i = i + 1) sel = sel | (v_bus[i*8 +: 8] & {8{mask[i] & (place[i] == y)}});
                end
                always @(posedge clk) if (op_en) q <= sel & {8{ld}};
                assign va[b*8 +: 8] = q;
            end else begin : g_l
                e37_bank13 U_BANK (.clk(bclk), .csb(~req), .addr({{(11-RW){1'b0}}, row}), .dout(bq[b*DW +: DW]));
                reg was, on;
                always @(posedge clk) if (rd & any) was <= act[b];
                always @(posedge clk) if (op_en) on <= was & ld;
                wire [4:0] ln = bq[b*DW+8 +: 5];
                assign va[b*8 +: 8] = v_bus[ln*8 +: 8] & {8{on}};
            end
        end
    endgenerate

    // sum of the eight products, added two cycles after their row was read
    integer j;
    reg signed [23:0] next;
    always @(*) begin
        next = sum;
        for (j = 0; j < NB; j = j + 1) next = next + $signed(va[j*8 +: 8]) * $signed(bq[j*DW +: 8]);
    end
    always @(posedge clk)
        if (go) sum <= 24'sd0; else if (acc & rv) sum <= next;
endmodule
