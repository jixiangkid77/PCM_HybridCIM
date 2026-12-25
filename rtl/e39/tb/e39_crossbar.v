//============================================================
// e39_crossbar.v   (P2R-E39: the PCM crossbar as an array of all 61,470 weights at their places)
//============================================================
// Simulation model with the ports of rtl/e37/tb/e37_crossbar_in_place.v, compiled in its
// place. The array is given to the simulation as it is programmed: +pcm_cells=<file> holds
// one INT8 value per weight in the order of the network, 0 where a cell is vacated. A step
// adds the products of the 25 weights that the engines address. The assignment bits do not
// enter the sum, so the result shows what the array gives without the address map; they are
// compared with the vacated cells (+pcm_place=<file>, 1 = protected), and a line with ERROR
// reports a difference. The result comes after the latency of rtl/src/pcm_crossbar.v.
// Drift is not part of this model.
//============================================================
`timescale 1ns/1ps
module e37_crossbar_in_place #(
    parameter integer K = 25, parameter integer DATA_WIDTH = 8, parameter integer ADDR_WIDTH = 16, parameter integer ACC_WIDTH = 24,
    parameter integer PCM_TOTAL = 61470, parameter integer MULTI_CYCLE_LATENCY = 8, parameter DATA_DIR = "", parameter COMMON_DIR = ""
)(
    input  wire clk, input wire rst_n, input wire start,
    input  wire [2:0] layer_id, input wire [K*DATA_WIDTH-1:0] v_bus, input wire [K*ADDR_WIDTH-1:0] addr_bus, input wire [K-1:0] vacated,
    input  wire enable_drift, input wire [15:0] drift_t,
    output reg signed [ACC_WIDTH-1:0] mac_result, output reg result_valid
);
    localparam integer N = 61470;
    reg signed [DATA_WIDTH-1:0] cells [0:N-1];
    reg                         prot  [0:N-1];
    integer i;
    reg [8*200-1:0] f;
    initial begin
        for (i = 0; i < N; i = i + 1) begin cells[i] = 0; prot[i] = 1'b0; end
        if ($value$plusargs("pcm_cells=%s", f)) $readmemh(f, cells); else $display("E39: ERROR no +pcm_cells=<file>");
        if ($value$plusargs("pcm_place=%s", f)) $readmemh(f, prot);  else $display("E39: ERROR no +pcm_place=<file>");
    end
    wire [16:0] first = layer_id == 3'd0 ? 17'd0 : layer_id == 3'd1 ? 17'd150 : layer_id == 3'd2 ? 17'd2550 : layer_id == 3'd3 ? 17'd50550 : 17'd60630;

    // the sum of the step; the lanes past the fan-in of a layer have address 0 and activation 0
    integer k;
    reg [16:0] at;
    reg signed [ACC_WIDTH-1:0] sum;
    always @(*) begin
        sum = 0; at = 0;
        for (k = 0; k < K; k = k + 1) begin
            at = first + {1'b0, addr_bus[k*ADDR_WIDTH +: ADDR_WIDTH]};
            if (at < N) sum = sum + $signed(v_bus[k*DATA_WIDTH +: DATA_WIDTH]) * cells[at];
        end
    end
    reg [MULTI_CYCLE_LATENCY:0] t;                       // t[c] is set in cycle s + 1 + c
    reg signed [ACC_WIDTH-1:0] held;
    always @(posedge clk)
        if (!rst_n) begin t <= 0; result_valid <= 1'b0; mac_result <= 0; end
        else begin
            t <= {t[MULTI_CYCLE_LATENCY-1:0], start};
            if (start) held <= sum;
            result_valid <= t[MULTI_CYCLE_LATENCY-1];
            if (t[MULTI_CYCLE_LATENCY-1]) mac_result <= held;
            if (start && |t[MULTI_CYCLE_LATENCY-1:0]) $display("E39: ERROR %0t: a step starts while the array converts", $time);
            if (start && enable_drift) $display("E39: ERROR %0t: drift is not part of this model", $time);
        end

    // assignment bits against the array
    integer j;
    reg [16:0] aj;
    always @(posedge clk) if (rst_n && start) for (j = 0; j < K; j = j + 1) begin
        aj = first + {1'b0, addr_bus[j*ADDR_WIDTH +: ADDR_WIDTH]};
        if (aj < N && prot[aj] !== vacated[j] && !(j > 0 && addr_bus[j*ADDR_WIDTH +: ADDR_WIDTH] == 0))
            $display("E39: ERROR %0t: assignment bit of lane %0d differs from the array at weight %0d", $time, j, aj);
    end
endmodule
