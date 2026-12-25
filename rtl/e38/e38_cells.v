//============================================================
// e38_cells.v   (P2R-E38: the last gate of an enable and of a selection, mapped on their own, and the clock pulse of a bank)
//============================================================
// Some inputs of the enables of registers and clock gates come over paths with two or more
// cycles (scripts/e38/e38_constraints.tcl) and still move at the clock edges in between. At
// these edges the turn (a) is 0, and as the last gate is kept, nothing passes. The same for
// a selection: while sel is 1, b may move. The synthesis maps each module by itself, so the
// logic before and after is not merged with it.
// e38_pulse: a bank precharges its bit lines while its clock is high, and the replica of its
// timing has to settle in the same time: at ss, -40 C, 1.60 V it reads wrong words when the
// clock is high for 4.7 ns (reports/e38/bank). A read has two cycles, so the pulse may be longer
// than half a cycle: its falling edge comes later by a delay cell, the rising edge does not.
//============================================================
`timescale 1ns/1ps
module e38_and (input wire a, input wire b, output wire y);
    assign y = a & b;
endmodule
module e38_sel #(parameter integer W = 1) (input wire sel, input wire [W-1:0] a, input wire [W-1:0] b, output wire [W-1:0] y);
    assign y = sel ? a : b;
endmodule
module e38_pulse (input wire a, output wire y);
`ifdef SYNTHESIS
    wire d;
    sky130_fd_sc_hd__dlygate4sd3_1 U_DLY (.A(a), .X(d));
    sky130_fd_sc_hd__or2_4 U_OR (.A(a), .B(d), .X(y));
`else
    assign y = a;
`endif
endmodule
