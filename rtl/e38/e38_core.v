//============================================================
// e38_core.v   (P2R-E38: lookup controller for the map and for the list pointers)
//============================================================
// e37_core.v (reading ahead, parking and the clock gate as there) with the entry of
// rtl/e38/e38_entry.v, with macro and address of a lookup worked out before it enters the
// queue, and without the start of a step, which waits here for the first row of its words
// (rtl/e38/e38_ahead.v). The clock of a ROM macro is high for five cycles as there, and
// the word is taken at the edge that ends them, ten ns later than there: at ss, -40 C and
// 1.60 V the access of the macros takes more than 30 ns (reports/e38/rom). For that unit it gives, from
// registers,
//   cur_*   buffer slot (and entry within a pointer word) of the present entry
//   nx_*    the same for the entry that follows it in a fully connected layer
//   have    the slots whose word is in the buffer or enters it at the end of this cycle
// The words of two entries that follow each other never share a slot.
//
// Two lookups can wait. That is enough when a new address comes at least 13 cycles after the
// start of a step with the present one, or after this one has stood for 28 cycles without a
// start (an entry of a convolutional layer, which needs a single lookup, may go sooner); the
// engines keep the address of a step for at least 13 cycles, and a third lookup sets err_queue,
// which the simulation reports. The reset lasts at least three cycles and ends in step with the
// clock; after it the ROM macros are precharged for T_PRE_LOOK cycles before the first read.
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps

module e38_core #(
    parameter integer LIST       = 0,
    parameter integer NSLOT      = 8,
    parameter integer NM         = 7,
    parameter integer EPM        = 383,       // entries per macro
    parameter [8:0]   PARK_ADDR  = 9'd383,
    parameter integer T_HIGH     = 5,
    parameter integer T_CS       = 1,
    parameter integer T_PRE_LOOK = 9,
    parameter integer T_PRE_PARK = 5,
    parameter integer T_EXPECT   = 15
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire [2:0]    layer_id,
    input  wire [15:0]   a0,
    input  wire          cap_zero,      // the word being captured has a zero bit

    // ROM control
    output reg  [NM-1:0] rom_clk,
    output reg  [NM-1:0] rom_cs,
    output reg           rom_park,
    output reg  [8:0]    rom_addr,
    output reg           cap,
    output reg  [2:0]    cap_m,         // macro of the word, five cycles before it is taken
    output reg  [2:0]    cap_slot,
    output wire [NSLOT-1:0] cap_en,
    output reg  [NM-1:0] park_end,

    // present and next entry
    output wire          change,        // the address is not the one looked at last,
    output wire          fast,          // but the one worked out ahead
    output wire          same,
    output wire          idle,          // same, without the look at the address in this cycle
    output wire          soon,          // the present entry is on its way out,
    output wire          known,         // and is the one worked out ahead
    output wire          upd,           // it is given: cur_* and nx_* follow in the next cycle
    output wire          wrap,          // with upd: the last entry of a layer, followed by the first (rtl/e38/e38_entry.v)
    output reg  [2:0]    cur_slot,
    output reg           cur_v,         // lane 0 reads an entry
    output reg  [1:0]    cur_k,
    output reg  [2:0]    cur_layer,
    output reg  [2:0]    nx_slot,
    output reg           nx_v,
    output reg  [1:0]    nx_k,
    output wire [NSLOT-1:0] have,

    // observability (counters only in simulation; 0 after synthesis)
    output reg  [31:0]   n_lookup_reads,
    output reg  [31:0]   n_park_reads,
    output reg           err_queue
);

    // first word after each layer: 2,482 entries, or 621 pointers
    localparam [11:0] END0 = LIST != 0 ? 12'd2   : 12'd6,    END1 = LIST != 0 ? 12'd26  : 12'd102, END2 = LIST != 0 ? 12'd506 : 12'd2022,
                      END3 = LIST != 0 ? 12'd611 : 12'd2442, END4 = LIST != 0 ? 12'd621 : 12'd2482;
    localparam [2:0]  SMASK = NSLOT - 1;      // slot numbers modulo NSLOT

    // ---------------- entry -> {macro, address} ----------------
    function [11:0] map_entry;              // {macro[2:0], address[8:0]}
        input [11:0] e;
        reg [2:0] m; reg [7:0] lo;
        begin
            if (LIST != 0) m = {2'd0, e >= 12'd383};
            else m = {2'd0, e >= 12'd383} + {2'd0, e >= 12'd766} + {2'd0, e >= 12'd1149} +
                     {2'd0, e >= 12'd1532} + {2'd0, e >= 12'd1915} + {2'd0, e >= 12'd2298};
            lo = {1'b0, e[6:0]} + {5'd0, m};                          // e - 383 m = e + m - 3 m 128, modulo 512
            map_entry = {m, e[8:7] + m[1:0] + {1'b0, lo[7]}, lo[6:0]};
        end
    endfunction
    function [2:0] layer_of;
        input [11:0] e;
        layer_of = (e < END0) ? 3'd0 : (e < END1) ? 3'd1 : (e < END2) ? 3'd2 : (e < END3) ? 3'd3 : (e < END4) ? 3'd4 : 3'd7;
    endfunction
    function [11:0] layer_end;
        input [2:0] l;
        case (l)
            3'd0: layer_end = END0; 3'd1: layer_end = END1; 3'd2: layer_end = END2;
            3'd3: layer_end = END3; 3'd4: layer_end = END4; default: layer_end = 12'd0;
        endcase
    endfunction

    // ---------------- entry of the lane-0 address ----------------
    wire        gclk;
    wire        en_busy, v0, more;
    wire [2:0]  layer;
    wire [11:0] e_all, e_all1;
    e38_entry U_ENTRY (.clk(gclk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0),
        .busy(en_busy), .change(change), .fast(fast), .same(same), .idle(idle), .soon(soon), .known(known), .upd(upd), .layer(layer), .v(v0), .e(e_all), .e1(e_all1), .more(more), .wrap(wrap));
    wire [11:0] e0 = LIST != 0 ? {2'b00, e_all[11:2]} : e_all;
    wire [1:0]  k0 = LIST != 0 ? e_all[1:0] : 2'd0;             // LIST = 1: entry within the pointer word

    // ---------------- buffer tags ----------------
    reg [11:0]      tag [0:NSLOT-1];
    reg [NSLOT-1:0] tv;
    reg [NSLOT-1:0] dv;
    reg [2:0]       ptr;

    wire [11:0] e_next = LIST == 0 ? e_all1 : wrap ? {2'b00, e_all1[11:2]} : e0 + 12'd1;
    reg  [2:0]  hit_idx;  reg hit;
    reg  [2:0]  nhit_idx; reg nhit;
    integer s;
    always @(*) begin
        hit = 1'b0; hit_idx = 3'd0; nhit = 1'b0; nhit_idx = 3'd0;
        for (s = NSLOT - 1; s >= 0; s = s - 1) begin
            if (tv[s] && tag[s] == e0)     begin hit  = 1'b1; hit_idx  = s; end
            if (tv[s] && tag[s] == e_next) begin nhit = 1'b1; nhit_idx = s; end
        end
    end

    // ---------------- current entry ----------------
    wire       fc_layer  = (layer == 3'd2) || (layer == 3'd3) || (layer == 3'd4);
    wire       want_next = v0 && fc_layer && (e_next < layer_end(layer));

    wire       new_d   = upd && v0 && !hit;
    wire       nstays  = nhit && !(new_d && nhit_idx == ptr);            // the word of the next entry is not the one given away for this one
    wire       new_p   = upd && want_next && !nstays;
    wire [2:0] slot_d  = ptr;
    wire       skip    = new_p && !new_d && v0 && (hit_idx == ptr);      // the slot of the entry in use is not given away
    wire [2:0] slot_p  = (new_d || skip) ? (ptr + 3'd1) & SMASK : ptr;

    // the entry after e is in the same fully connected layer and in the same macro: no parking read until it has come
    function follows;
        input [11:0] e;
        reg [2:0] l;
        begin
            l = layer_of(e);
            follows = (l == 3'd2 || l == 3'd3 || l == 3'd4) && (e + 12'd1 != layer_end(l)) &&
                      !(e == 12'd382 || e == 12'd765 || e == 12'd1148 || e == 12'd1531 || e == 12'd1914 || e == 12'd2297);
        end
    endfunction

    // ---------------- lookups that wait, oldest first ----------------
    // A lookup is {follows, buffer slot, macro, address}. New ones (q_d: the present entry, q_p: the next one) stand
    // in registers of their own for one cycle, from which they can be issued, and then move up to the queue rq. The
    // slots are given away in the same cycle, which leaves the comparison with the tags a cycle of its own: upd is
    // never high in two consecutive cycles, and e0 and e_next do not change in the cycle after it (rtl/e38/e38_entry.v).
    reg        q_d, q_p, q_s;
    reg [15:0] m_d, m_p;
    wire [NSLOT-1:0] given = ({{(NSLOT-1){1'b0}}, q_d} << m_d[14:12]) | ({{(NSLOT-1){1'b0}}, q_p} << m_p[14:12]);
    assign have = (dv & ~given) | cap_en;
    reg [1:0]  rq_v;
    reg [15:0] rq_0, rq_1;
    wire [3:0] wv = {q_p, q_d, rq_v};

    // ---------------- ROM sequencer ----------------
    localparam [1:0] SQ_IDLE = 2'd0, SQ_SETUP = 2'd1, SQ_HIGH = 2'd2;
    reg [1:0]  sq;
    reg [2:0]  hc;
    reg [2:0]  op_m;
    reg        op_park;
    reg [2:0]  op_slot;
    reg        op_x;
    reg [3:0]  lowc [0:NM-1];
    reg [3:0]    rest;                  // cycles since the end of the last read, up to 15
    reg [NM-1:0] needs_park;
    reg [NM-1:0] expect_more;
    genvar gs;
    generate for (gs = 0; gs < NSLOT; gs = gs + 1) begin : capen
        assign cap_en[gs] = cap && (cap_slot == gs);
    end endgenerate

    wire [15:0] q0    = rq_v[0] ? rq_0 : q_d ? m_d : m_p;
    wire        q0_ok = (|wv) && (lowc[q0[11:9]] >= T_PRE_LOOK - 2);
    // In a fully connected layer a lookup starts every 14 cycles, and a read keeps the sequencer for 7. A parking read
    // therefore starts right at the end of a read of another macro, or once no lookup has come for 15 cycles.
    wire        room  = (rest == 4'd0) || (rest == 4'd15);
    reg  [2:0]  pk_m;  reg pk_ok;  integer mm;
    always @(*) begin
        pk_ok = 1'b0; pk_m = 3'd0;
        for (mm = NM - 1; mm >= 0; mm = mm - 1)
            if (room && needs_park[mm] && (!expect_more[mm] || lowc[mm] >= T_EXPECT - 1) && (lowc[mm] >= T_PRE_PARK - 2) &&
                !(wv[0] && rq_0[11:9] == mm) && !(wv[1] && rq_1[11:9] == mm) && !(wv[2] && m_d[11:9] == mm) && !(wv[3] && m_p[11:9] == mm)) begin
                pk_ok = 1'b1; pk_m = mm;
            end
    end
    wire        pop     = (sq == SQ_IDLE) && q0_ok;
    wire        zero;                   // the word that is taken in this cycle has a zero bit
    e38_and U_ZERO (.a(cap), .b(cap_zero), .y(zero));

    // ---------------- clock gate of the controller ----------------
    reg counting;  integer c;
    always @(*) begin counting = 1'b0; for (c = 0; c < NM; c = c + 1) if (!rom_clk[c] && lowc[c] != 4'd15) counting = 1'b1; end
    // new work comes only with en_busy, so the rest of the state may be looked at one cycle late
    reg  hold;
    always @(posedge gclk) hold <= !rst_n || en_busy || (|wv) || (sq != SQ_IDLE) || cap || (|park_end) || (|needs_park) || counting;
    wire busy = !rst_n || en_busy || hold;
`ifdef SYNTHESIS
    sky130_fd_sc_hd__dlclkp_4 U_CCG (.CLK(clk), .GATE(busy), .GCLK(gclk));
`else
    wire cg_en = clk ? cg_en : busy;            // the behaviour of the cell: a latch open while clk is low, and an AND
    assign gclk = clk & cg_en;
`endif

    integer i;
    always @(posedge gclk) begin
        if (!rst_n) begin
            tv <= 0; dv <= 0; ptr <= 0;
            for (i = 0; i < NSLOT; i = i + 1) tag[i] <= 12'd0;
            cur_v <= 1'b0; cur_slot <= 3'd0; cur_k <= 2'd0; cur_layer <= 3'd7;
            nx_v <= 1'b0; nx_slot <= 3'd0; nx_k <= 2'd0;
            rq_v <= 2'b00; rq_0 <= 16'd0; rq_1 <= 16'd0;
            sq <= SQ_IDLE; hc <= 3'd0; op_m <= 3'd0; op_park <= 1'b0; op_slot <= 3'd0; op_x <= 1'b0; rest <= 4'd15;
            for (i = 0; i < NM; i = i + 1) lowc[i] <= 4'd0;
            needs_park <= {NM{1'b0}}; expect_more <= {NM{1'b0}}; park_end <= {NM{1'b0}};
            rom_clk <= {NM{1'b0}}; rom_cs <= {NM{1'b0}}; rom_park <= 1'b0; rom_addr <= 9'd0;
            cap <= 1'b0; cap_m <= 3'd0; cap_slot <= 3'd0; q_d <= 1'b0; q_p <= 1'b0; q_s <= 1'b0; m_d <= 16'd0; m_p <= 16'd0;
            n_lookup_reads <= 0; n_park_reads <= 0; err_queue <= 1'b0;
        end else begin
            cap      <= 1'b0;
            park_end <= {NM{1'b0}};

            for (i = 0; i < NM; i = i + 1)
                if (!rom_clk[i] && lowc[i] != 4'd15) lowc[i] <= lowc[i] + 4'd1;

            case (sq)
                SQ_IDLE: begin
                    if (rest != 4'd15) rest <= rest + 4'd1;
                    if (q0_ok) begin                              // lookup read of the queue head
                        op_m <= q0[11:9]; op_park <= 1'b0; op_slot <= q0[14:12]; op_x <= q0[15];
                        rom_addr <= q0[8:0];
                        rom_park <= 1'b0;
                        sq <= SQ_SETUP;
                    end else if (pk_ok) begin                     // parking read
                        op_m <= pk_m; op_park <= 1'b1;
                        rom_addr <= PARK_ADDR;
                        rom_park <= 1'b1;
                        sq <= SQ_SETUP;
                    end
                end
                SQ_SETUP: begin
                    rom_clk[op_m] <= 1'b1;
                    if (!op_park) cap_m <= op_m;
                    hc <= 3'd0;
                    sq <= SQ_HIGH;
                end
                SQ_HIGH: begin
                    hc <= hc + 3'd1;
                    if (hc == T_CS - 1) rom_cs[op_m] <= 1'b1;
                    if (hc == T_HIGH - 2 && !op_park) begin cap <= 1'b1; cap_slot <= op_slot; end
                    if (hc == T_HIGH - 1) begin
                        rom_clk[op_m] <= 1'b0; rom_cs[op_m] <= 1'b0; lowc[op_m] <= 4'd0;
                        rom_park <= 1'b0; rest <= 4'd0;
                        sq <= SQ_IDLE;
                        if (op_park) begin
                            needs_park[op_m] <= 1'b0;
                            park_end[op_m]   <= 1'b1;
`ifndef SYNTHESIS
                            n_park_reads     <= n_park_reads + 1;
`endif
                        end else begin
                            dv[op_slot]       <= 1'b1;
                            needs_park[op_m]  <= zero;
`ifndef SYNTHESIS
                            n_lookup_reads    <= n_lookup_reads + 1;
`endif
                            expect_more[op_m] <= op_x;
                        end
                    end
                end
                default: sq <= SQ_IDLE;
            endcase

            begin : qupd
                reg [3:0] a, b, c;
                a = pop ? wv & (wv - 4'd1) : wv;                // without the one that is issued
                b = a & (a - 4'd1);
                c = b & (b - 4'd1);
                rq_v <= {|b, |a};
                rq_0 <= a[0] ? rq_0 : a[1] ? rq_1 : a[2] ? m_d : m_p;
                rq_1 <= b[1] ? rq_1 : b[2] ? m_d : m_p;
                if (|c) err_queue <= 1'b1;
            end

            if (upd) begin
                cur_v <= v0; cur_k <= k0; cur_layer <= layer;
                if (v0) cur_slot <= hit ? hit_idx : slot_d;
                nx_v <= v0 && more;
                if (LIST != 0 && k0 != 2'd3 && !wrap) begin nx_slot <= hit ? hit_idx : slot_d; nx_k <= k0 + 2'd1; end
                else begin nx_slot <= nstays ? nhit_idx : slot_p; nx_k <= (LIST != 0 && wrap) ? e_all1[1:0] : 2'd0; end
            end
            q_d <= new_d; q_p <= new_p; q_s <= skip;
            if (upd) begin
                m_d <= {follows(e0), slot_d, map_entry(e0)};
                m_p <= {follows(e_next), slot_p, map_entry(e_next)};
            end
            if (q_d) begin tag[m_d[14:12]] <= e0;     tv[m_d[14:12]] <= 1'b1; dv[m_d[14:12]] <= 1'b0; end
            if (q_p) begin tag[m_p[14:12]] <= e_next; tv[m_p[14:12]] <= 1'b1; dv[m_p[14:12]] <= 1'b0; end
            ptr <= (ptr + {2'd0, q_d} + {2'd0, q_p} + {2'd0, q_s}) & SMASK;

        end
    end
`ifndef SYNTHESIS
    // cap_m is allowed five cycles to the buffer, as the clock of the macro
    reg       upd1;
    reg [2:0] m1, age;
    always @(posedge clk) begin
        upd1 <= rst_n && upd; m1 <= cap_m;
        age <= (cap_m !== m1) ? 3'd2 : (age != 3'd7) ? age + 3'd1 : age;      // cycles from the edge at which cap_m changed to the end of the next one
        if (rst_n && cap && (cap_m !== m1 || age < 3'd5)) $display("E38: ERROR %0t: word taken %0d cycles after its macro was selected", $time, age);
        if (rst_n && upd && upd1) $display("E38: ERROR %0t: two entries in consecutive cycles", $time);
        if (rst_n && err_queue)   $display("E38: ERROR %0t: more than two lookups wait", $time);
    end
`endif
endmodule
