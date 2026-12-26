//============================================================
// e41_full.v   (P2R-E41: all K weights of a step computed digitally, for comparison)
//============================================================
// What the array would be replaced by: every weight in the banks, lane k in bank k mod M at row
// k / M of the step, so there is no place to compute and no activation to look for. Same banks,
// cycles and sum as e41_exact with GAPS = 1: Q = ceil(K / M) rows, row 0 read at edge s-1, the sum
// complete 2Q + 1 cycles after the start, 2Q + 3 with M > 8.
//============================================================
`timescale 1ns/1ps
module e41_full #(
    parameter integer K  = 25,
    parameter integer LM = 3,
    parameter integer SW = 12,
    parameter integer AW = 24,
    parameter integer M  = 1 << LM,
    parameter integer Q  = (K + M - 1) / M
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             rd0,
    input  wire             go,
    input  wire [SW-LM-1:0] row0,
    input  wire [K*8-1:0]   v_bus,
    output reg  [M-1:0]     bank_en,
    output wire [SW-LM-1:0] bank_row,
    input  wire [M*8-1:0]   bank_q,
    output wire             done,
    output wire signed [AW-1:0] sum
);
    localparam integer X  = M > 8 ? 2 : 0;
    localparam integer RB = Q > 1 ? $clog2(Q) : 1;
    reg [2*Q+1+X:1] t;
    always @(posedge clk or negedge rst_n) if (!rst_n) t <= 0; else t <= {t, go};
    assign done = t[2*Q+1+X];
    reg [RB-1:0] row, nxt;
    reg          rd, ld, acc;
    integer c, i;
    always @(*) begin
        rd = rd0 | (go && Q > 1); ld = go; acc = 1'b0;
        for (c = 1; c < Q; c = c + 1) begin
            if (t[2*c]) ld = 1'b1;
            if (t[2*c] && c + 1 < Q) rd = 1'b1;
        end
        for (c = 1; c <= Q; c = c + 1) if (t[2*c]) acc = 1'b1;
    end
    always @(posedge clk or negedge rst_n) if (!rst_n) row <= 0; else if (ld) row <= row == Q - 1 ? {RB{1'b0}} : row + 1'b1;
    always @(posedge clk) if (rd) nxt <= rd0 ? {{(RB-1){1'b0}}, (Q > 1)} : nxt + 1'b1;
    reg  [SW-LM-1:0] row_n;
    assign bank_row = rd0 ? row0 : row_n;
    always @(posedge clk) if (rd) row_n <= bank_row + 1'b1;
    always @(*) for (i = 0; i < M; i = i + 1) bank_en[i] = rd && ((rd0 ? 0 : nxt) * M + i < K);

    reg  [M*8-1:0] w, q, sel;
    // a bank without a weight in the last row gives an old word: its activation is 0
    always @(*) begin
        sel = 0;
        for (c = 0; c < Q; c = c + 1) for (i = 0; i < M; i = i + 1)
            if (c * M + i < K) sel[8*i +: 8] = sel[8*i +: 8] | (v_bus[((c * M + i) % K) * 8 +: 8] & {8{row == c}});
    end
    always @(posedge clk) if (ld) begin w <= bank_q; q <= sel; end
    e41_sum #(.M(M), .AW(AW)) U_SUM (.clk(clk), .rst_n(rst_n), .go(go), .acc(acc), .v(q), .w(w), .sum(sum));
endmodule
