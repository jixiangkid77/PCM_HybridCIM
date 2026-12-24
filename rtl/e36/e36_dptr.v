//============================================================
// e36_dptr.v   (P2R-E36: address map that stores the bank address)
//============================================================
// The map of E9.1 with the same 37 bits per entry of 25 weights in the
// same seven ROM macros, but with the place of the first protected
// weight of the entry as row and bank of the pool in place of a count
// within the layer (stored inverted, scripts/e36/e36_tools.py tables):
//   w[36:30] row, w[29:25] bank, w[24:0] assignment bits
// No layer base is added and no address is divided by 25; the crossbar
// keeps every weight at its place, so no PCM address is formed.
// Controller rtl/e9/amu9_core.v and rtl/e8/amu_entry.v, unchanged.
//
// Place  : rtl/e36/
//============================================================
`timescale 1ns/1ps
module e36_dptr (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [2:0]  layer_id,
    input  wire [15:0] a0,
    input  wire        start_req,
    output wire        start_go,
    output wire        stall,
    output wire [6:0]  q0,
    output wire [4:0]  m0,
    output wire [24:0] mask,
    output wire [31:0] n_lookup_reads,
    output wire [31:0] n_park_reads
);
    localparam integer NM    = 7;
    localparam integer NSLOT = 8;

    wire        v0;
    wire [11:0] e0;
    amu_entry U_ENTRY (.layer_id(layer_id), .a0(a0), .v0(v0), .e0(e0), .flat0(), .in_dim(), .is_fc());

    wire [NM-1:0]    rom_clk, rom_cs;
    wire [8:0]       rom_addr;
    wire             cap;
    wire [2:0]       cap_m, cur_slot;
    wire [NSLOT-1:0] cap_en;
    wire             ready, out_ok;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m];

    amu9_core #(.K(1), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .v0(v0), .e0(e0),
        .start_req(start_req), .mismatch(1'b0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .cur_slot(cur_slot), .cur_ready(ready), .out_ok(out_ok), .start_go(start_go), .stall(stall),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .n_stall_cycles(), .n_starts(),
        .err_mismatch(), .err_lane0(), .err_queue()
    );

    genvar g;
    generate
        for (g = 0; g < NM; g = g + 1) begin : mac
            e9_rom #(.MACRO(g)) U_ROM (.clk0(rom_clk[g]), .cs0(rom_cs[g]), .addr0(rom_addr), .dout0(dout[g]));
        end
    endgenerate

    reg [36:0] buf_w [0:NSLOT-1];
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[36:0];
        end
    endgenerate
    wire [36:0] w = ~buf_w[cur_slot];
    assign q0 = w[36:30]; assign m0 = w[29:25]; assign mask = w[24:0] & {25{out_ok & v0}};
endmodule
