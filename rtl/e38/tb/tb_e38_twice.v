//============================================================
// tb_e38_twice.v   (P2R-E38: two inferences of the accelerator without a reset in between)
//============================================================
// Runs rtl/tb/tb_lenet5_back_to_back_v3.v (class and cycle of both inferences of one image)
// and compares every result of the compute unit, 16,684 per inference, and the cycles
// between the results of the second inference with those of the first; no start may be held.
//============================================================
`timescale 1ns/1ps
module tb_e38_twice;
    tb_lenet5_back_to_back_v3 T ();
    localparam integer N = 16684;
    reg signed [23:0] res [0:N-1];
    integer gap [0:N-1];
    integer n = 0, bad = 0, moved = 0, held = 0, t = 0, t0 = 0;
    wire clk = T.clk;
    always @(posedge clk) if (T.rst_n) begin
        t <= t + 1;
        if (T.DUT.u_imc.amu_stall_dbg) held <= held + 1;
        if (T.DUT.u_imc.result_valid) begin
            n <= n + 1; t0 <= t;
            if (n < N) begin res[n] <= T.DUT.u_imc.mac_result; gap[n] <= t - t0; end
            else begin
                if (T.DUT.u_imc.mac_result !== res[n - N]) bad <= bad + 1;
                if (n > N && t - t0 != gap[n - N]) moved <= moved + 1;
            end
        end
    end
    final begin
        $display("E38 twice: %0d results, %0d of the second inference different, %0d in another cycle, %0d cycles with a held start, %0d lookup and %0d parking reads",
                 n, bad, moved, held, T.DUT.u_imc.amu_lookup_reads, T.DUT.u_imc.amu_park_reads);
        if (n == 2 * N && bad == 0 && moved == 0 && held == 0) $display("E38 twice: PASS"); else $display("E38 twice: FAIL");
    end
endmodule
