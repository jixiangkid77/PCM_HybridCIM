//============================================================
// e37_entry.v   (P2R-E37: map entry of the lane-0 address within the clock)
//============================================================
// The arithmetic of rtl/e8/amu_entry.v (divisions by constants) takes longer
// than a clock cycle. In a fully connected layer the address changes one cycle
// before the start of a step, but there every step reads the entry after that of
// the step before; in all other cases the address is stable for 24 cycles or more
// before the start. So
//   - the address of the next entry of a fully connected layer is worked out ahead
//     (a_nx, e_nx); when the new address equals it, the entry is known at once:
//     upd in the cycle of the change, from registers and one comparison;
//   - any other address goes through amu_entry, from a register to a register in
//     two cycles, and upd follows three cycles after the change.
// upd is high for one cycle with the new entry on v and e; same is high while the
// last entry given belongs to the present layer and address.
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_entry (
    input  wire        clk,             // gated: runs while busy is high
    input  wire        rst_n,
    input  wire [2:0]  layer_id,
    input  wire [15:0] a0,
    output wire        busy,
    output wire        same,
    output wire        upd,
    output wire [2:0]  layer,           // layer of the entry given with upd
    output wire        v,               // lane 0 reads an entry
    output wire [11:0] e
);
    reg  [2:0]  k_l;                    // layer and address looked at last
    reg  [15:0] k_a;
    reg         init;
    wire        change = !init || (layer_id != k_l) || (a0 != k_a);

    // next entry of a fully connected layer
    reg         nx_v;
    reg  [15:0] a_nx;
    reg  [11:0] e_nx;
    reg  [8:0]  f_nx;                   // its place in the input vector
    wire        fast = change && nx_v && (layer_id == k_l) && (a0 == a_nx);

    // any other address
    reg  [1:0]  calc;                   // 1, 2: arithmetic; 3: result
    wire        m_v;
    wire [11:0] m_e;
    wire [8:0]  m_f;
    amu_entry U_ARITH (.layer_id(k_l), .a0(k_a), .v0(m_v), .e0(m_e), .flat0(m_f), .in_dim(), .is_fc());
    reg         ar_v;
    reg  [11:0] ar_e;
    reg  [8:0]  ar_f;

    assign upd   = fast || (calc == 2'd3 && !change);
    assign same  = !change && (calc == 2'd0);
    assign layer = k_l;
    assign v     = (calc == 2'd3) ? ar_v : 1'b1;
    assign e     = (calc == 2'd3) ? ar_e : e_nx;

    // the entry after the one given last
    reg         prep;
    reg  [8:0]  f_q;
    reg  [11:0] e_q;
    wire        fc     = (k_l == 3'd2) || (k_l == 3'd3) || (k_l == 3'd4);
    wire [8:0]  in_dim = (k_l == 3'd2) ? 9'd400 : (k_l == 3'd3) ? 9'd120 : 9'd84;
    wire [11:0] last_e = (k_l == 3'd2) ? 12'd2021 : (k_l == 3'd3) ? 12'd2441 : 12'd2481;
    wire [9:0]  f_25   = {1'b0, f_q} + 10'd25;
    wire        wrap   = f_25 >= {1'b0, in_dim};
    wire [8:0]  stride = wrap ? in_dim - f_q : 9'd25;

    assign busy = change || (calc != 2'd0) || prep;

    always @(posedge clk) begin
        if (!rst_n) begin
            init <= 1'b0; k_l <= 3'd0; k_a <= 16'd0; calc <= 2'd0; prep <= 1'b0; nx_v <= 1'b0;
            a_nx <= 16'd0; e_nx <= 12'd0; f_nx <= 9'd0; f_q <= 9'd0; e_q <= 12'd0;
            ar_v <= 1'b0; ar_e <= 12'd0; ar_f <= 9'd0;
        end else begin
            init <= 1'b1;
            if (change) begin k_l <= layer_id; k_a <= a0; nx_v <= 1'b0; end
            if (change)             calc <= fast ? 2'd0 : 2'd1;
            else if (calc != 2'd0)  calc <= calc + 2'd1;
            if (calc == 2'd2) begin ar_v <= m_v; ar_e <= m_e; ar_f <= m_f; end
            prep <= upd && v;
            if (upd) begin e_q <= e; f_q <= (calc == 2'd3) ? ar_f : f_nx; end
            if (prep && !change) begin
                nx_v <= fc && (e_q != last_e);
                a_nx <= k_a + {7'd0, stride};
                e_nx <= e_q + 12'd1;
                f_nx <= wrap ? 9'd0 : f_25[8:0];
            end
        end
    end
endmodule
