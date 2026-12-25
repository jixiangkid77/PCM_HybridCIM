//============================================================
// e38_entry.v   (P2R-E38: map entry of the lane-0 address at the slow corner)
//============================================================
// e37_entry.v with two changes for a clock of 10 ns at ss, 100 C, 1.60 V:
//   - the divisions by constants of rtl/e8/amu_entry.v have three cycles from register
//     to register;
//   - when the new address is the one worked out ahead, that is known in the cycle of
//     the change (fast), and same is high from the next cycle on; otherwise it is high
//     from the fourth cycle after the change on.
// The entry itself leaves from registers: upd is high for one cycle with it on v and e, in
// the first or the second cycle of same, and soon from the first cycle of same to upd;
// known: the entry on its way out is the one worked out ahead. more: another entry of the
// same fully connected layer follows e. An entry whose address goes again in the cycle in
// which it would be taken over is not given (no upd).
//
// After the last entry of a fully connected layer comes, if that entry was not worked out
// ahead, the first one of the layer (wrap): when an inference opens the layer, the address
// first shows the last entry of the inference before, and then goes to 0 one cycle before
// the first start.
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_entry (
    input  wire        clk,             // gated: runs while busy is high
    input  wire        rst_n,
    input  wire [2:0]  layer_id,
    input  wire [15:0] a0,
    output wire        busy,
    output wire        change,          // the address is not the one looked at last
    output wire        fast,            // it is the one worked out ahead
    output wire        same,
    output wire        idle,            // same, without the look at the address in this cycle
    output wire        soon,
    output wire        known,
    output reg         upd,
    output reg  [2:0]  layer,           // layer of the entry given with upd
    output wire        v,               // lane 0 reads an entry
    output wire [11:0] e,
    output wire [11:0] e1,              // e + 1
    output wire        more,
    output wire        wrap             // e is the last entry of the layer, and the first one follows
);
    reg  [2:0]  k_l;                    // layer and address looked at last
    reg  [15:0] k_a;
    reg         init;
    assign      change = !init || (layer_id != k_l) || (a0 != k_a);

    // next entry of a fully connected layer
    reg         nx_v;
    reg  [15:0] a_nx;
    reg  [11:0] e_nx;
    reg  [8:0]  f_nx;                   // its place in the input vector
    assign      fast = nx_v && (layer_id == k_l) && (a0 == a_nx);        // a_nx is never k_a
    reg         fq;

    // any other address
    reg  [1:0]  calc;                   // 1, 2, 3: arithmetic
    wire        m_v;
    wire [11:0] m_e;
    wire [8:0]  m_f;
    amu_entry U_ARITH (.layer_id(k_l), .a0(k_a), .v0(m_v), .e0(m_e), .flat0(m_f), .in_dim(), .is_fc());

    // the entry given
    reg         r_v;
    reg  [11:0] r_e, r_e1;
    reg         r_w;
    reg  [8:0]  r_f;                    // its place in the input vector
    reg         fq2;                    // fq one cycle later
    wire        out = fq || (calc == 2'd3);
    assign idle  = init && (calc == 2'd0);
    assign same  = !change && (calc == 2'd0);
    assign v     = r_v;
    assign e     = r_e;
    assign e1    = r_e1;
    // m_*: three cycles after k_l and k_a; they may still move while an entry worked out ahead is taken
    wire        v_in;
    wire [11:0] e_in;
    wire [8:0]  f_in;
    e38_sel #(.W(22)) U_PICK (.sel(fq), .a({1'b1, e_nx, f_nx}), .b({m_v, m_e, m_f}), .y({v_in, e_in, f_in}));
    wire [15:0] a_last  = (k_l == 3'd2) ? 16'd47975 : (k_l == 3'd3) ? 16'd10060 : 16'd831;      // address of the last entry of the layer
    wire [11:0] k_first = (k_l == 3'd2) ? 12'd102  : (k_l == 3'd3) ? 12'd2022 : 12'd2442;
    wire        w_in    = !fq && (k_l >= 3'd2) && (k_l <= 3'd4) && (k_a == a_last);
    assign soon  = out || upd;
    assign known = fq || fq2;

    // the entry after the one given last
    wire        prep   = upd && v;
    wire        fc     = (layer == 3'd2) || (layer == 3'd3) || (layer == 3'd4);
    wire [8:0]  in_dim = (layer == 3'd2) ? 9'd400 : (layer == 3'd3) ? 9'd120 : 9'd84;
    wire [11:0] last_e = (layer == 3'd2) ? 12'd2021 : (layer == 3'd3) ? 12'd2441 : 12'd2481;
    wire [9:0]  f_25   = {1'b0, r_f} + 10'd25;
    wire        row_end = f_25 >= {1'b0, in_dim};
    wire [8:0]  stride = row_end ? in_dim - r_f : 9'd25;
    assign      more   = fc && ((e != last_e) || r_w);
    assign      wrap   = r_w;

    assign busy = change || fq || fq2 || (calc != 2'd0) || upd;

    always @(posedge clk) begin
        if (!rst_n) begin
            init <= 1'b0; k_l <= 3'd0; k_a <= 16'd0; calc <= 2'd0; nx_v <= 1'b0; fq <= 1'b0; fq2 <= 1'b0; r_w <= 1'b0;
            a_nx <= 16'd0; e_nx <= 12'd0; f_nx <= 9'd0; r_f <= 9'd0; r_e <= 12'd0; r_e1 <= 12'd0; r_v <= 1'b0; layer <= 3'd0; upd <= 1'b0;
        end else begin
            init <= 1'b1;
            fq   <= change && fast;
            fq2  <= fq;
            if (change) begin k_l <= layer_id; k_a <= a0; nx_v <= 1'b0; end
            if (change)             calc <= fast ? 2'd0 : 2'd1;
            else if (calc != 2'd0)  calc <= calc + 2'd1;
            upd  <= out && !change;
            if (out) begin
                layer <= k_l;
                r_v <= v_in;
                r_e <= e_in;
                r_w <= w_in;
                r_e1 <= w_in ? k_first : e_in + 12'd1;
                r_f <= f_in;
            end
            if (prep && !change) begin                                  // not for an address that has gone again
                nx_v <= more;
                a_nx <= r_w ? 16'd0 : k_a + {7'd0, stride};
                e_nx <= r_e1;
                f_nx <= (r_w || row_end) ? 9'd0 : f_25[8:0];
            end
        end
    end
`ifndef SYNTHESIS
    // the time that the layout is checked for: three cycles from the address registers to the entry
    reg [2:0] age;
    always @(posedge clk) begin
        if (!rst_n || change) age <= 3'd1; else if (age != 3'd7) age <= age + 3'd1;
        if (rst_n && out && !fq && age < 3'd3) $display("E38: ERROR %0t: entry taken %0d cycles after the address", $time, age);
    end
`endif
endmodule
