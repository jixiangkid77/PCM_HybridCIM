//============================================================
// e38_map.v   (P2R-E38: address-map unit of the final design)
//============================================================
// Reads the ROM of E9.2 unchanged, one word per entry of 25 weights:
//   w[24:0]      assignment bits, 0 = protected
//   w[36:25]     number of protected weights before the entry in its layer, inverted
// and gives what the exact path needs: the place of the first protected
// weight of the entry in the SRAM, s0 = layer base + count, and the
// assignment bits. The 25 lanes of a step always read one entry, so no
// address is formed per lane; the crossbar keeps every weight at its place
// and needs none. With CW = 15 the count also takes the three bits that
// are constant at 5 % (more than 4,095 protected weights in a layer).
// Controller rtl/e38/e38_core.v; the choice of the word and the start of a step
// rtl/e38/e38_ahead.v. The first place of a layer has to stand when its first entry is
// fetched: that of layer 0, which is fetched right after the reset, from the reset on (it
// is 0), those of the other layers before the inference starts.
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_map #(
    parameter integer CW = 12,               // bits of the count
    parameter integer SW = 12                // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire [2:0]    layer_id,
    input  wire [15:0]   a0,
    input  wire          start_req,
    input  wire [15:0]   base,               // first place of the layer
    input  wire          run,
    input  wire          last,
    output wire          start_go,
    output wire          stall,
    output wire          rd0,
    output wire [SW-1:0] s0,
    output wire [24:0]   mask,
    output wire [31:0]   n_lookup_reads,
    output wire [31:0]   n_park_reads
);
    localparam integer NM    = 7;
    localparam integer NSLOT = 8;

    wire [NM-1:0]    rom_clk, rom_cs;
    wire [8:0]       rom_addr;
    wire             cap;
    wire [2:0]       cap_m, cur_slot, cur_layer, nx_slot, ls;
    wire [NSLOT-1:0] cap_en, have;
    wire             change, fast, same, soon, upd, wrap, cur_v, nx_v, lv, take;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m];

    e38_core #(.LIST(0), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .change(change), .fast(fast), .same(same), .idle(), .soon(soon), .known(), .upd(upd), .wrap(wrap),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(), .cur_layer(cur_layer), .nx_slot(nx_slot), .nx_v(nx_v), .nx_k(), .have(have),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .err_queue()
    );
    e38_ahead #(.NSLOT(NSLOT)) U_AHEAD (
        .clk(clk), .rst_n(rst_n), .start_req(start_req), .change(change), .fast(fast), .same(same), .soon(soon), .upd(upd), .wrap(wrap),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(2'd0), .cur_layer(cur_layer), .nx_slot(nx_slot), .nx_v(nx_v), .nx_k(2'd0), .have(have),
        .run(run), .last(last), .start_go(start_go), .stall(stall), .rd0(rd0), .take(take), .ls(ls), .lv(lv), .lk()
    );

    genvar g;
    generate
        for (g = 0; g < NM; g = g + 1) begin : mac
            e9_rom #(.MACRO(g)) U_ROM (.clk0(rom_clk[g]), .cs0(rom_cs[g]), .addr0(rom_addr), .dout0(dout[g]));
        end
    endgenerate

    reg [CW+24:0] buf_w [0:NSLOT-1];
    wire [NSLOT*(CW+25)-1:0] all;
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[CW+24:0];
            assign all[g*(CW+25)+:(CW+25)] = buf_w[g];
        end
    endgenerate
    // the first place of the layer changes with ls: an address that jumps to another layer leaves a read under way as it is
    reg [SW-1:0] lbase;
    always @(posedge clk) if (take) lbase <= base[SW-1:0];
`ifndef SYNTHESIS
    always @(posedge clk) if (rst_n && start_go && lbase !== base[SW-1:0]) $display("E38: ERROR %0t: the first place of the layer came after its word", $time);
`endif
    e38_place #(.CW(CW), .SW(SW)) U_PLACE (.words(all), .ls(ls), .lv(lv), .base(lbase), .s0(s0), .mask(mask));
endmodule

// The word of slot ls and the place of its first weight; two cycles from ls to every use.
module e38_place #(parameter integer CW = 12, parameter integer SW = 12) (
    input  wire [8*(CW+25)-1:0] words, input wire [2:0] ls, input wire lv, input wire [SW-1:0] base,
    output wire [SW-1:0] s0, output wire [24:0] mask);
    wire [7:0] hot = 8'd1 << ls;
    wire [CW+24:0] w;
    genvar g, b;
    generate for (b = 0; b < CW + 25; b = b + 1) begin : B
        wire [7:0] of;
        for (g = 0; g < 8; g = g + 1) begin : S assign of[g] = words[g*(CW+25)+b] & hot[g]; end
        assign w[b] = ~|of;
    end endgenerate
    assign s0   = base + w[CW+24:25];
    assign mask = w[24:0] & {25{lv}};
endmodule
