//============================================================
// e37_ptr.v   (P2R-E37: pointer unit of the list with eight banks)
//============================================================
// Gives the place of the first protected weight of the entry of the
// running step in the SRAM, s0, and their number n. One ROM word serves
// four entries, stored inverted (scripts/e37/e37_tools.py tables):
//   w[SW+19:20] place of the first protected weight of the first entry
//   w[19:15], w[14:10], w[9:5], w[4:0]  numbers of entries 3, 2, 1, 0
// Controller rtl/e37/e37_core.v, entry of a step rtl/e37/e37_entry.v.
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_ptr #(
    parameter integer SW = 12                // bits of a place in the SRAM
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire [2:0]    layer_id,
    input  wire [15:0]   a0,
    input  wire          start_req,
    output wire          start_go,
    output wire          stall,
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
    wire [2:0]       cap_m, cur_slot;
    wire [NSLOT-1:0] cap_en;
    wire             cur_v;
    wire [1:0]       k;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m[0]];

    e37_core #(.LIST(1), .K(1), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0),
        .start_req(start_req), .mismatch(1'b0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(k), .cur_ready(), .out_ok(), .start_go(start_go), .stall(stall),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .n_stall_cycles(), .n_starts(),
        .err_mismatch(), .err_lane0(), .err_queue()
    );

    genvar g;
    generate
        for (g = 0; g < NM; g = g + 1) begin : mac
            e9_rom #(.MACRO(g)) U_ROM (.clk0(rom_clk[g]), .cs0(rom_cs[g]), .addr0(rom_addr), .dout0(dout[g]));
        end
    endgenerate

    reg [SW+19:0] buf_w [0:NSLOT-1];
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[SW+19:0];
        end
    endgenerate
    wire [SW+19:0] w = ~buf_w[cur_slot[1:0]];
    wire [6:0]  pre = (k > 0 ? {2'd0, w[4:0]} : 7'd0) + (k > 1 ? {2'd0, w[9:5]} : 7'd0) + (k > 2 ? {2'd0, w[14:10]} : 7'd0);
    assign s0 = w[SW+19:20] + pre;
    wire [4:0]  nk  = k == 0 ? w[4:0] : k == 1 ? w[9:5] : k == 2 ? w[14:10] : w[19:15];
    assign n  = nk & {5{cur_v}};
endmodule
