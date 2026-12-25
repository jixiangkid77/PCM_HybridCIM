//============================================================
// e38_ptr.v   (P2R-E38: pointer unit of the list with eight banks)
//============================================================
// Gives the place of the first protected weight of an entry in the SRAM, s0, and
// their number n, behind the controller and the reading ahead of the map
// (rtl/e38/e38_core.v, e38_ahead.v). One ROM word serves four entries, stored inverted
// (scripts/e37/e37_tools.py tables):
//   w[SW+19:20] place of the first protected weight of the first entry
//   w[19:15], w[14:10], w[9:5], w[4:0]  numbers of entries 3, 2, 1, 0
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_ptr #(
    parameter integer SW = 12                // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire [2:0]    layer_id,
    input  wire [15:0]   a0,
    input  wire          start_req,
    input  wire          run,
    input  wire          last,
    output wire          start_go,
    output wire          stall,
    output wire          rd0,
    output wire [SW-1:0] s0,
    output wire [4:0]    n,
    output wire [31:0]   n_lookup_reads,
    output wire [31:0]   n_park_reads
);
    localparam integer NM    = 2;
    localparam integer NSLOT = 4;

    wire [NM-1:0]    rom_clk, rom_cs;
    wire [8:0]       rom_addr;
    wire             cap;
    wire [2:0]       cap_m, cur_slot, cur_layer, nx_slot, ls;
    wire [1:0]       cur_k, nx_k, lk;
    wire [NSLOT-1:0] cap_en, have;
    wire             change, fast, same, soon, upd, wrap, cur_v, nx_v, lv;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m[0]];

    e38_core #(.LIST(1), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .change(change), .fast(fast), .same(same), .idle(), .soon(soon), .known(), .upd(upd), .wrap(wrap),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(cur_k), .cur_layer(cur_layer), .nx_slot(nx_slot), .nx_v(nx_v), .nx_k(nx_k), .have(have),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .err_queue()
    );
    e38_ahead #(.NSLOT(NSLOT)) U_AHEAD (
        .clk(clk), .rst_n(rst_n), .start_req(start_req), .change(change), .fast(fast), .same(same), .soon(soon), .upd(upd), .wrap(wrap),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(cur_k), .cur_layer(cur_layer), .nx_slot(nx_slot), .nx_v(nx_v), .nx_k(nx_k), .have(have),
        .run(run), .last(last), .start_go(start_go), .stall(stall), .rd0(rd0), .ls(ls), .lv(lv), .lk(lk)
    );

    genvar g;
    generate
        for (g = 0; g < NM; g = g + 1) begin : mac
            e9_rom #(.MACRO(g)) U_ROM (.clk0(rom_clk[g]), .cs0(rom_cs[g]), .addr0(rom_addr), .dout0(dout[g]));
        end
    endgenerate

    reg [SW+19:0] buf_w [0:NSLOT-1];
    wire [NSLOT*(SW+20)-1:0] all;
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[SW+19:0];
            assign all[g*(SW+20) +: (SW+20)] = buf_w[g];
        end
    endgenerate
    e38_pplace #(.SW(SW)) U_PLACE (.words(all), .ls(ls[1:0]), .k(lk), .lv(lv), .s0(s0), .n(n));
endmodule

// The pointer of slot ls, the place of its entry k and its number; two cycles from ls and k to every use.
module e38_pplace #(parameter integer SW = 12) (
    input wire [4*(SW+20)-1:0] words, input wire [1:0] ls, input wire [1:0] k, input wire lv,
    output wire [SW-1:0] s0, output wire [4:0] n);
    wire [SW+19:0] w = ~words[ls*(SW+20) +: (SW+20)];
    wire [6:0]  pre = (k > 0 ? {2'd0, w[4:0]} : 7'd0) + (k > 1 ? {2'd0, w[9:5]} : 7'd0) + (k > 2 ? {2'd0, w[14:10]} : 7'd0);
    assign s0 = w[SW+19:20] + pre;
    wire [4:0]  nk  = k == 0 ? w[4:0] : k == 1 ? w[9:5] : k == 2 ? w[14:10] : w[19:15];
    assign n  = nk & {5{lv}};
endmodule
