//============================================================
// e38_dptr.v   (P2R-E38: address map for 25 banks behind the controller of the final design)
//============================================================
// The words of rtl/e37/e37_dptr.v: row and bank of the first protected weight of an
// entry in place of the count, so that no address is divided by 25. All words of a step
// are read in one turn, which leaves time within the step: nothing is read before the
// start, and the start passes when the word of the entry is in the buffer. The slot of
// the entry is on cur_slot from the second cycle after the start on at the latest.
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_dptr (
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

    wire [NM-1:0]    rom_clk, rom_cs;
    wire [8:0]       rom_addr;
    wire             cap;
    wire [2:0]       cap_m, cur_slot, nx_slot;
    wire [NSLOT-1:0] cap_en, have;
    wire             idle, upd, known, cur_v, nx_v;
    wire [39:0]      dout [0:NM-1];
    wire [39:0]      dsel = dout[cap_m];

    e38_core #(.LIST(0), .NSLOT(NSLOT), .NM(NM)) U_CORE (
        .clk(clk), .rst_n(rst_n), .layer_id(layer_id), .a0(a0), .cap_zero(~&dsel),
        .rom_clk(rom_clk), .rom_cs(rom_cs), .rom_park(), .rom_addr(rom_addr),
        .cap(cap), .cap_m(cap_m), .cap_slot(), .cap_en(cap_en), .park_end(),
        .change(), .fast(), .same(), .idle(idle), .soon(), .known(known), .upd(upd), .wrap(),
        .cur_slot(cur_slot), .cur_v(cur_v), .cur_k(), .cur_layer(), .nx_slot(nx_slot), .nx_v(nx_v), .nx_k(), .have(have),
        .n_lookup_reads(n_lookup_reads), .n_park_reads(n_park_reads), .err_queue()
    );
    // while known is high the present entry is still the next one of the controller
    reg  pend;
    wire want  = pend || start_req;
    wire ready = known ? have[nx_slot] : !upd && (!cur_v || have[cur_slot]);
    assign start_go = want && idle && ready;
    assign stall    = want && !start_go;
    always @(posedge clk or negedge rst_n) if (!rst_n) pend <= 1'b0; else if (want) pend <= stall;

    genvar g;
    generate
        for (g = 0; g < NM; g = g + 1) begin : mac
            e9_rom #(.MACRO(g)) U_ROM (.clk0(rom_clk[g]), .cs0(rom_cs[g]), .addr0(rom_addr), .dout0(dout[g]));
        end
    endgenerate

    reg [36:0] buf_w [0:NSLOT-1];
    wire [NSLOT*37-1:0] all;
    generate
        for (g = 0; g < NSLOT; g = g + 1) begin : slot
            always @(posedge clk) if (cap_en[g]) buf_w[g] <= dsel[36:0];
            assign all[g*37+:37] = buf_w[g];
        end
    endgenerate
    wire [11:0] w;
    e38_place #(.CW(12), .SW(12)) U_PLACE (.words(all), .ls(cur_slot), .lv(cur_v), .base(12'd0), .s0(w), .mask(mask));
    assign q0 = w[11:5]; assign m0 = w[4:0];
endmodule
