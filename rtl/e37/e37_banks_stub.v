// black boxes of the SRAM banks of E37 for synthesis (up to 2,048 words; the unused address bits are constant)
(* blackbox *) module e37_bank8  (input wire clk, input wire csb, input wire [10:0] addr, output wire [7:0]  dout); endmodule
(* blackbox *) module e37_bank13 (input wire clk, input wire csb, input wire [10:0] addr, output wire [12:0] dout); endmodule
