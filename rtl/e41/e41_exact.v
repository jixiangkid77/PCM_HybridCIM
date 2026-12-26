//============================================================
// e41_exact.v   (P2R-E41: the exact path of a step for K lanes and M banks)
//============================================================
// rtl/e38/e38_exact.v with the number of lanes, of banks and of turns as parameters. A step
// has K weights, those marked in mask are protected and lie at consecutive places from s0,
// place p in bank p mod M at row p / M. R = floor((K + 2M - 2) / M) rows hold any number of
// them at any s0. Cycle s = start of the step (go); edge c ends cycle c - 1:
//   edge s-1      row 0 is read (rd0 in cycle s-2)
//   edge s+1+2r   the words of row r and their activations are taken, r = 0..R-1, two cycles
//                 after the read of the row; row r+1 is read
//   edge s+3+2r   the products of row r, two cycles later: added to the sum if M <= 8, else
//                 the sums of eight products are registered
//   edge s+5+2r   M > 8: these are added to the sum, another two cycles later
// The sum is complete 2R + 1 cycles after the start, 2R + 3 with M > 8, and stands until the
// first row of the next step is added. With EARLY = 1 a step ends with the last row that holds
// a weight of it: r rows, at least one, take the place of R. The next step may start 2R + 2
// cycles after this one (2r + 2 with EARLY), whatever M. The inputs s0, num, mask and v_bus of
// a step stand from edge s-3 to edge s+2R-1, the last at which a row is taken.
// GAPS = 1: R = ceil(K / M) rows are enough, if a step that would reach into a further row starts at
//          bank 0 of the next one; the place of the first weight comes from outside, so only the
//          contents of the store and of the map differ
// NUM = 0: the number of protected weights is counted from mask, as in rtl/e38/e38_exact.v
// NUM = 1: it comes with the first place from the map (num), since for many lanes the count takes
//          longer than the two cycles from the inputs to the read of row 0
// SEL = 0: every bank compares its place with those of all lanes, as in rtl/e38/e38_exact.v
// SEL = 1: a network moves the activations of the protected lanes together (e41_route), the
//          row picks M of them and a rotation by the first bank brings each to its bank
//============================================================
`timescale 1ns/1ps
module e41_exact #(
    parameter integer K  = 25,
    parameter integer LM = 3,                            // M = 2^LM banks
    parameter integer SW = 12,                           // bits of a place
    parameter integer AW = 24,                           // bits of the sum
    parameter integer SEL = 0,
    parameter integer EARLY = 0,
    parameter integer GAPS = 0,
    parameter integer NUM = 0,
    parameter integer M  = 1 << LM,
    parameter integer R  = GAPS != 0 ? (K + M - 1) / M : (K + 2*M - 2) / M,   // turns
    parameter integer PW = $clog2(R*M + (GAPS != 0 ? 1 : 0)),     // bits of a place counted from bank 0 of the first row, and of the number of all
    parameter integer NW = $clog2(K + 1)
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             rd0,
    input  wire             go,
    input  wire [SW-1:0]    s0,
    input  wire [NW-1:0]    num,
    input  wire [K-1:0]     mask,
    input  wire [K*8-1:0]   v_bus,
    output wire [M-1:0]     bank_en,
    output wire [SW-LM-1:0] bank_row,
    input  wire [M*8-1:0]   bank_q,
    output wire             done,                        // the sum is complete in this cycle
    output wire signed [AW-1:0] sum
);
    localparam integer X  = M > 8 ? 2 : 0;               // cycles for the sums of eight products
    localparam integer RB = R > 1 ? $clog2(R) : 1;
    reg  [2*R:1]  t;                                     // t[c] is set in cycle s + c
    reg  [RB-1:0] row, nxt;                              // the row that is taken next, the row that is read next
    reg           rd, ld, acc;
    wire          fin;                                   // the products of the last row are added
    wire [PW:0]   stop;                                  // the place after the last weight, from bank 0 of the first row
    integer c;
    generate if (EARLY == 0) begin : g_fix
        reg  [X+1:1] e;                                  // cycles since the products of the last row were added
        always @(posedge clk or negedge rst_n)
            if (!rst_n) begin t <= 0; e <= 0; end
            else begin t <= {t[2*R-1:1], go}; e <= {e, t[2*R]}; end
        assign done = e[X+1];
        assign fin  = 1'b0;
    end else begin : g_early
        reg  [X+3:1] e;                                  // cycles since the last row that holds a weight was taken
        wire [RB:0] rows = row + 1'b1;
        wire        last = ld && (stop <= rows * M);
        always @(posedge clk or negedge rst_n)
            if (!rst_n) begin t <= 0; e <= 0; end
            else begin t <= last ? {2*R{1'b0}} : {t[2*R-1:1], go}; e <= {e[X+2:1], last}; end
        assign done = e[X+3];
        assign fin  = e[2];
    end endgenerate

    always @(*) begin
        rd = rd0 | (go && R > 1); ld = go; acc = fin;
        for (c = 1; c < R; c = c + 1) begin
            if (t[2*c]) ld = 1'b1;
            if (t[2*c] && c + 1 < R) rd = 1'b1;
        end
        for (c = 1; c <= R; c = c + 1) if (t[2*c]) acc = 1'b1;
    end
    // both rows stand for two cycles before their use
    always @(posedge clk or negedge rst_n)
        if (!rst_n) row <= 0;
        else if (ld) row <= (row == R - 1 || (EARLY != 0 && stop <= (row + 1) * M)) ? {RB{1'b0}} : row + 1'b1;
    always @(posedge clk) if (rd) nxt <= rd0 ? {{(RB-1){1'b0}}, (R > 1)} : nxt + 1'b1;
    wire [RB-1:0] r = rd0 ? {RB{1'b0}} : nxt;

    // places of the lanes: set bits below every lane, counted in a tree
    wire [K*PW-1:0] pre;
    wire [PW-1:0]   cnt;
    e41_count #(.K(K), .W(PW)) U_COUNT (.mask(mask), .pre(pre), .n(cnt));
    wire [LM-1:0] off = s0[LM-1:0];
    genvar k, b;
    wire [K*PW-1:0] place;
    generate if (SEL == 0) begin : g_place
        for (k = 0; k < K; k = k + 1) begin : LN assign place[PW*k +: PW] = pre[PW*k +: PW] + off; end
    end else begin : g_noplace assign place = 0; end endgenerate
    wire [PW-LM:0] row_w = row;
    generate if (NUM == 0) begin : g_count assign stop = {1'b0, cnt} + off; end
    else             begin : g_num   assign stop = num + {{(PW+1-LM){1'b0}}, off}; end endgenerate

    reg  [SW-LM-1:0] row_n;
    assign bank_row = rd0 ? s0[SW-1:LM] : row_n;
    always @(posedge clk) if (rd) row_n <= bank_row + 1'b1;

    reg  [M*8-1:0] w, q;
    wire [M*8-1:0] sel;
    generate for (b = 0; b < M; b = b + 1) begin : BANK
        wire [PW-1:0] x = r * M + b;
        assign bank_en[b] = rd && ({1'b0, x} < stop) && (r != 0 || b >= off);
    end endgenerate
    always @(posedge clk) if (ld) begin w <= bank_q; q <= sel; end
    generate if (SEL == 0) begin : g_cmp
        for (b = 0; b < M; b = b + 1) begin : B
            e41_pick #(.K(K), .PW(PW), .LM(LM), .B(b)) U_PICK (.v(v_bus), .mask(mask), .place(place), .row(row_w), .y(sel[8*b +: 8]));
        end
    end else begin : g_net
        e41_route #(.K(K), .LM(LM), .RB(RB), .PW(PW)) U_ROUTE (.v(v_bus), .mask(mask), .pre(pre), .off(off), .row(row), .y(sel));
    end endgenerate

    e41_sum #(.M(M), .AW(AW)) U_SUM (.clk(clk), .rst_n(rst_n), .go(go), .acc(acc), .v(q), .w(w), .sum(sum));
endmodule

// The products of a row, two cycles after it was taken, and their sum over the rows. The first row
// of a step starts the sum anew; first stands for two cycles before its use, like the products. With more than eight banks the sums of eight
// products are registered and added two cycles later.
module e41_sum #(parameter integer M = 8, parameter integer AW = 24)
    (input wire clk, input wire rst_n, input wire go, input wire acc, input wire [M*8-1:0] v, input wire [M*8-1:0] w, output reg signed [AW-1:0] sum);
    localparam integer G = (M + 7) / 8;
    wire signed [18:0] s [0:G-1];
    reg first;                                           // from the start of a step until its first row is added
    always @(posedge clk) if (go) first <= 1'b1; else if (acc) first <= 1'b0;
    genvar g;
    generate
        for (g = 0; g < G; g = g + 1) begin : D
            if (M == 4) begin : four e41_dot4 U_DOT (.v(v), .w(w), .s(s[g])); end
            else begin : eight       e41_dot8 U_DOT (.v(v[64*g +: 64]), .w(w[64*g +: 64]), .s(s[g])); end
        end
        if (G == 1) begin : one
            wire [AW-1:0] next;
            e41_add #(.W(AW)) U_ADD (.a(first ? {AW{1'b0}} : sum), .b({{(AW-19){s[0][18]}}, s[0]}), .y(next));
            always @(posedge clk) if (acc) sum <= next;
        end else begin : more
            reg signed [18:0] h [0:G-1];
            reg signed [AW-1:0] a;
            reg  [2:1] on;
            reg first_h;
            integer j;
            always @(posedge clk or negedge rst_n) if (!rst_n) on <= 0; else on <= {on[1], acc};
            always @(posedge clk) if (acc) begin
                first_h <= first;
                for (j = 0; j < G; j = j + 1) h[j] <= s[j];
            end
            always @(*) begin a = first_h ? {AW{1'b0}} : sum; for (j = 0; j < G; j = j + 1) a = a + h[j]; end
            always @(posedge clk) if (on[2]) sum <= a;
        end
    endgenerate
endmodule

// a + b with parallel prefix carries, for the sum behind the products in the same two cycles
module e41_add #(parameter integer W = 24) (input wire [W-1:0] a, input wire [W-1:0] b, output wire [W-1:0] y);
    localparam integer D = $clog2(W);
    wire [W-1:0] g [0:D], p [0:D];
    genvar d, i;
    assign g[0] = a & b;
    assign p[0] = a ^ b;
    generate for (d = 0; d < D; d = d + 1) begin : L
        for (i = 0; i < W; i = i + 1) begin : N
            if (i >= (1 << d)) begin : up
                assign g[d+1][i] = g[d][i] | (p[d][i] & g[d][i - (1 << d)]);
                assign p[d+1][i] = p[d][i] & p[d][i - (1 << d)];
            end else begin : low
                assign g[d+1][i] = g[d][i];
                assign p[d+1][i] = p[d][i];
            end
        end
    end endgenerate
    assign y = p[0] ^ {g[D][W-2:0], 1'b0};
endmodule

// SEL = 0: the activation of the lane whose place is bank B in the given row
module e41_pick #(parameter integer K = 25, parameter integer PW = 5, parameter integer LM = 3, parameter integer B = 0)
    (input wire [K*8-1:0] v, input wire [K-1:0] mask, input wire [K*PW-1:0] place, input wire [PW-LM:0] row, output reg [7:0] y);
    wire [PW:0] at = {row, B[LM-1:0]};
    integer i;
    always @(*) begin
        y = 8'd0;
        for (i = 0; i < K; i = i + 1) y = y | (v[i*8 +: 8] & {8{mask[i] & ({1'b0, place[i*PW +: PW]} == at)}});
    end
endmodule

// SEL = 1: the j-th protected lane to position j (moved by the number of the other lanes below it,
// a stage for each bit from the lowest on, in which no two meet), then the row and the first bank
module e41_route #(parameter integer K = 25, parameter integer LM = 3, parameter integer RB = 2, parameter integer PW = 5)
    (input wire [K*8-1:0] v, input wire [K-1:0] mask, input wire [K*PW-1:0] pre, input wire [LM-1:0] off, input wire [RB-1:0] row, output wire [(8<<LM)-1:0] y);
    localparam integer D = $clog2(K), M = 1 << LM, Q = (K + M - 1) / M;
    wire [7:0]   a [0:D][0:K-1];                         // activation, 0 if the lane is not protected
    wire [D-1:0] m [0:D][0:K-1];                         // how far it still has to move
    genvar d, k, c, l;
    generate
        for (k = 0; k < K; k = k + 1) begin : I
            wire [PW-1:0] z = k - pre[PW*k +: PW];
            assign a[0][k] = v[8*k +: 8] & {8{mask[k]}};
            assign m[0][k] = z[D-1:0] & {D{mask[k]}};
        end
        for (d = 0; d < D; d = d + 1) begin : S
            for (k = 0; k < K; k = k + 1) begin : N
                wire here = ~m[d][k][d];
                if (k + (1 << d) < K) begin : two
                    wire there = m[d][k + (1 << d)][d];
                    assign a[d+1][k] = (a[d][k] & {8{here}}) | (a[d][k + (1 << d)] & {8{there}});
                    assign m[d+1][k] = (m[d][k] & {D{here}}) | (m[d][k + (1 << d)] & {D{there}});
                end else begin : one
                    assign a[d+1][k] = a[d][k] & {8{here}};
                    assign m[d+1][k] = m[d][k] & {D{here}};
                end
            end
        end
        // column c holds positions c, c + M, ...; bank b = c + off takes the group of the row, or of the row before if c + off >= M
        wire [8*M-1:0] rot [0:LM];
        for (c = 0; c < M; c = c + 1) begin : C
            wire late = ({1'b0, c[LM-1:0]} + {1'b0, off}) >> LM;
            reg [7:0] p;
            integer i;
            always @(*) begin
                p = 8'd0;
                for (i = 0; i < Q; i = i + 1) if (i * M + c < K) p = p | (a[D][(i * M + c) % K] & {8{row == i + late}});
            end
            assign rot[0][8*c +: 8] = p;
        end
        for (l = 0; l < LM; l = l + 1) begin : T
            for (c = 0; c < M; c = c + 1) begin : R
                assign rot[l+1][8*c +: 8] = off[l] ? rot[l][8*((c - (1 << l)) & (M - 1)) +: 8] : rot[l][8*c +: 8];
            end
        end
        assign y = rot[LM];
    endgenerate
endmodule

// signed INT8 products of eight and of four words
`ifdef E41_DOT8_NETLIST
(* blackbox *) module e41_dot8 (input wire [63:0] v, input wire [63:0] w, output wire signed [18:0] s); endmodule
(* blackbox *) module e41_dot4 (input wire [31:0] v, input wire [31:0] w, output wire signed [18:0] s); endmodule
`else
module e41_dot8 (input wire [63:0] v, input wire [63:0] w, output reg signed [18:0] s);
    integer j;
    always @(*) begin s = 0; for (j = 0; j < 8; j = j + 1) s = s + $signed(v[j*8 +: 8]) * $signed(w[j*8 +: 8]); end
endmodule
module e41_dot4 (input wire [31:0] v, input wire [31:0] w, output reg signed [18:0] s);
    integer j;
    always @(*) begin s = 0; for (j = 0; j < 4; j = j + 1) s = s + $signed(v[j*8 +: 8]) * $signed(w[j*8 +: 8]); end
endmodule
`endif

// pre[k] = set bits of mask below lane k, n = all: parallel prefix over the lanes
module e41_count #(parameter integer K = 25, parameter integer W = 6) (input wire [K-1:0] mask, output wire [K*W-1:0] pre, output wire [W-1:0] n);
    localparam integer D = $clog2(K);
    wire [W-1:0] a [0:D][0:K-1];
    genvar d, k;
    generate
        for (k = 0; k < K; k = k + 1) begin : I assign a[0][k] = {{(W-1){1'b0}}, mask[k]}; end
        for (d = 0; d < D; d = d + 1) begin : LV
            for (k = 0; k < K; k = k + 1) begin : N
                if ((k >> d) & 1) assign a[d+1][k] = a[d][k] + a[d][((k >> d) << d) - 1];
                else              assign a[d+1][k] = a[d][k];
            end
        end
        assign pre[0 +: W] = {W{1'b0}};
        for (k = 1; k < K; k = k + 1) begin : O assign pre[W*k +: W] = a[D][k-1]; end
    endgenerate
    assign n = a[D][K-1];
endmodule
