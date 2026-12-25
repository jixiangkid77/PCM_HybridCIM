//============================================================
// e38_ahead.v   (P2R-E38: the first row of a step is read before the step starts)
//============================================================
// The bank reads of a step and its exact products fit the nine cycles of the PCM
// conversion at the slow corner only if the first of the up to four rows is read
// before the start. This unit chooses the buffered word (ls) that the exact path
// works on, reads the first row of its weights (rd0), and passes the start of the step
// when that row stands at the bank outputs:
//   cycle p      ls has changed to the slot of the entry
//   cycle p+1    rd0: the first row is read at the end of this cycle, two cycles after ls
//   cycle p+3    ready: the start may pass (the row is taken at the end of that cycle)
// Which entry, and when:
//   - an entry that was not worked out ahead: as soon as its word is in the buffer;
//   - in a fully connected layer the entry that follows, once the last row of the
//     running step has been taken (last): its address comes one cycle before its start;
//   - the first entry of a fully connected layer that opens with its last one (wrap);
//   - in conv1, whose entry stays for a whole feature map, the same entry again.
// Any other start waits for the row (stall), and the result is the same. The address of a
// step changes at least one cycle before its start is requested, as in the engines, and
// stands as rtl/e38/e38_core.v says.
//
// Place  : rtl/e38/
//============================================================
`timescale 1ns/1ps
module e38_ahead #(
    parameter integer NSLOT = 8
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             start_req,
    // rtl/e38/e38_core.v
    input  wire             change, fast, same, soon, upd, wrap,
    input  wire [2:0]       cur_slot,
    input  wire             cur_v,
    input  wire [1:0]       cur_k,
    input  wire [2:0]       cur_layer,
    input  wire [2:0]       nx_slot,
    input  wire             nx_v,
    input  wire [1:0]       nx_k,
    input  wire [NSLOT-1:0] have,
    // exact path
    input  wire             run,             // rows of the running step are still to be taken
    input  wire             last,            // the last one has just been taken
    output wire             start_go,
    output wire             stall,
    output wire             rd0,
    output wire             take,            // ls, lv and lk change at the end of this cycle
    output reg  [2:0]       ls,
    output reg              lv,
    output reg  [1:0]       lk
);
    localparam [2:0] SMASK = NSLOT - 1;
    reg       pend;
    reg       need, nxp;                     // the present, the next entry is to be looked up
    reg [3:1] p;
    reg       rdy, ahead;                    // ahead: ls is the next entry, not the present one
    reg       kept;                          // the present entry, still to be given by the controller, is on ls
    reg       fresh;                         // cur_* and nx_* belong to the present address
    wire      want = pend || start_req;
    wire      free = !(|p) && !rdy;
    assign start_go = want && rdy && !ahead;     // the address never changes in the cycle of a start
    assign stall    = want && !start_go;
    assign rd0      = p[2];

    wire      left  = change && !(fast && ahead);               // to an entry that is not on ls
    wire      again = want && same && (ahead || (free && !need && !soon));
    wire      cur_ok = !cur_v || have[cur_slot & SMASK];
    wire      go_cur = need && free && !run && cur_ok;
    wire      go_nx  = nxp && !need && free && !run && have[nx_slot & SMASK];
    wire      en = change || want || upd || last || need || nxp || (|p);

    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            pend <= 1'b0; need <= 1'b0; nxp <= 1'b0; p <= 3'd0; rdy <= 1'b0; ahead <= 1'b0; kept <= 1'b0; fresh <= 1'b0;
        end else if (en) begin
            pend <= stall;
            if (left || again) begin
                p <= 3'd0; rdy <= 1'b0; ahead <= 1'b0; nxp <= 1'b0; kept <= 1'b0; need <= again;
                if (left) fresh <= 1'b0;
            end else begin
                p <= {p[2:1], go_cur || go_nx};
                if (start_go) rdy <= 1'b0; else if (p[3]) rdy <= 1'b1;
                if (change || go_cur) ahead <= 1'b0; else if (go_nx) ahead <= 1'b1;
                if (change) kept <= 1'b1; else if (upd) kept <= 1'b0;
                if (upd) fresh <= 1'b1;
                if (upd) need <= !kept && !wrap;
                else if (last) need <= fresh && !nx_v && (cur_layer == 3'd0);
                else if (go_cur) need <= 1'b0;
                if (upd && wrap) nxp <= 1'b1;
                else if (last) nxp <= fresh && nx_v;
                else if (go_nx) nxp <= 1'b0;
            end
        end
    assign take = (go_cur || go_nx) && !left && !again;
    always @(posedge clk)
        if (take) begin
            ls <= go_cur ? cur_slot : nx_slot;
            lk <= go_cur ? cur_k    : nx_k;
            lv <= go_cur ? cur_v    : 1'b1;
        end
`ifndef SYNTHESIS
    always @(posedge clk) if (rst_n && want && change) $display("E38: ERROR %0t: address changed in the cycle of a start", $time);
`endif
endmodule
