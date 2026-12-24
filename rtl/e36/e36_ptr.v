//============================================================
// e36_ptr.v   (P2R-E36: pointer unit of the list unit)
//============================================================
// Gives, for the entry of the running step (the 25 weights read in one
// step, as in E9.1), where its list of protected weights starts in the
// banked pool and how long it is. One ROM word serves four entries,
// stored inverted (scripts/e36/e36_tools.py tables):
//   w[31:25] row and w[24:20] bank of the first protected weight of the
//            first entry; w[19:15], w[14:10], w[9:5], w[4:0] numbers of
//            protected weights of entries 3, 2, 1, 0; w[39:32] ones
// The start of entry k is that of entry 0 plus the numbers before it,
// in banks of 25. The entry computation is rtl/e8/amu_entry.v, unchanged.
//
// Place  : rtl/e36/
//============================================================
`timescale 1ns/1ps
module e36_ptr (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [2:0]  layer_id,
    input  wire [15:0] a0,
    input  wire        start_req,
    output wire        start_go,
    output wire        stall,
    output wire [6:0]  q0,
    output wire [4:0]  m0,
    output wire [4:0]  n,
    output wire [31:0] n_lookup_reads,
    output wire [31:0] n_park_reads
);
    localparam integer NM    = 2;
    localparam integer NSLOT = 4;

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
    wire [39:0]      dsel = dout[cap_m[0]];

    e36_core #(.K(1), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .v0(v0), .e0({2'b0, e0[11:2]}),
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

    reg [31:0] buf_w [0:NSLOT-1];
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[31:0];
        end
    endgenerate
    // {row[6:0], bank[4:0], n3, n2, n1, n0}, stored inverted
    wire [31:0] w  = ~buf_w[cur_slot[1:0]];
    wire [1:0]  k  = e0[1:0];
    wire [6:0]  pre = (k > 0 ? {2'd0, w[4:0]} : 7'd0) + (k > 1 ? {2'd0, w[9:5]} : 7'd0) + (k > 2 ? {2'd0, w[14:10]} : 7'd0);
    wire [6:0]  m  = {2'd0, w[24:20]} + pre;                    // <= 99
    wire [1:0]  qi = {1'b0, m >= 7'd25} + {1'b0, m >= 7'd50} + {1'b0, m >= 7'd75};
    wire [4:0]  sub = qi == 0 ? 5'd0 : qi == 1 ? 5'd25 : qi == 2 ? 5'd18 : 5'd11;   // 25 qi mod 32
    assign q0 = w[31:25] + {5'd0, qi};
    assign m0 = m[4:0] - sub;
    wire [4:0]  nk = k == 0 ? w[4:0] : k == 1 ? w[9:5] : k == 2 ? w[14:10] : w[19:15];
    assign n  = nk & {5{out_ok & v0}};
endmodule
