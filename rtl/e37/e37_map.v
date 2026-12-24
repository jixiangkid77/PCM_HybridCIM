//============================================================
// e37_map.v   (P2R-E37: address-map unit of the final design)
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
// Controller rtl/e37/e37_core.v, entry of a step rtl/e37/e37_entry.v.
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_map #(
    parameter integer CW = 12,               // bits of the count
    parameter integer SW = 12                // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire [2:0]    layer_id,
    input  wire [15:0]   a0,
    input  wire          start_req,
    input  wire [15:0]   base,               // first place of the layer
    output wire          start_go,
    output wire          stall,
    output wire [SW-1:0] s0,
    output wire [24:0]   mask,
    output wire [31:0]   n_lookup_reads,
    output wire [31:0]   n_park_reads,
    output wire [31:0]   n_stall_cycles,
    output wire [31:0]   n_starts,
    output wire [1:0]    errors              // {queue, lane 0}
);
    localparam integer NM    = 7;
    localparam integer NSLOT = 8;

    wire [NM-1:0]    rom_clk, rom_cs;
    wire [8:0]       rom_addr;
    wire             cap;
    wire [2:0]       cap_m, cur_slot;
    wire [NSLOT-1:0] cap_en;
    wire             cur_v;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m];

    e37_core #(.LIST(0), .K(1), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0),
        .start_req(start_req), .mismatch(1'b0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(), .cur_ready(), .out_ok(), .start_go(start_go), .stall(stall),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .n_stall_cycles(n_stall_cycles), .n_starts(n_starts),
        .err_mismatch(), .err_lane0(errors[0]), .err_queue(errors[1])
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
    wire [CW+24:0] n;
    e37_word #(.W(CW+25)) U_WORD (.words(all), .sel(cur_slot), .q(n));
    wire [CW+24:0] w = ~n;
    assign s0   = base[SW-1:0] + w[CW+24:25];
    assign mask = w[24:0] & {25{cur_v}};
endmodule
