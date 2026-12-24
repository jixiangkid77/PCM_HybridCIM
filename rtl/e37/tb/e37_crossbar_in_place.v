//============================================================
// e37_crossbar_in_place.v   (P2R-E37: the PCM crossbar with every weight at its place)
//============================================================
// Behavioural model behind the final address-map unit, which forms no PCM
// address: a step names the layer and the 25 weight indices, as the engines give
// them, and the assignment bits; the cell of a protected weight is vacated and
// adds nothing. The analog behaviour, the drift and the latency are those of
// rtl/src/pcm_crossbar.v, which is instantiated here unchanged; its weights are
// stored without the vacated ones, so this wrapper finds the stored index of a
// weight as its index minus the vacated cells before it. That table belongs to
// the model of the array, not to the hardware.
// +pcm_place=<file>: one hex digit per weight, 1 = protected (scripts/e37/e37_tools.py)
//============================================================
`timescale 1ns/1ps
module e37_crossbar_in_place #(
    parameter integer K = 25, parameter integer DATA_WIDTH = 8, parameter integer ADDR_WIDTH = 16, parameter integer ACC_WIDTH = 24,
    parameter integer PCM_TOTAL = 58396, parameter integer MULTI_CYCLE_LATENCY = 8, parameter DATA_DIR = "", parameter COMMON_DIR = ""
)(
    input  wire clk, input wire rst_n, input wire start,
    input  wire [2:0] layer_id, input wire [K*DATA_WIDTH-1:0] v_bus, input wire [K*ADDR_WIDTH-1:0] addr_bus, input wire [K-1:0] vacated,
    input  wire enable_drift, input wire [15:0] drift_t,
    output wire signed [ACC_WIDTH-1:0] mac_result, output wire result_valid
);
    localparam integer N = 61470;
    reg        prot  [0:N-1];
    reg [15:0] index [0:N-1];                            // stored index of a weight that is not protected
    integer i, c;
    reg [8*200-1:0] f;
    initial begin
        for (i = 0; i < N; i = i + 1) prot[i] = 1'b0;
        if ($value$plusargs("pcm_place=%s", f)) $readmemh(f, prot);
        else $display("[E37] no +pcm_place=<file>");
        c = 0;
        for (i = 0; i < N; i = i + 1) begin index[i] = c; if (!prot[i]) c = c + 1; end
        if (c != PCM_TOTAL) $display("[E37] %0d weights in the crossbar, %0d expected", c, PCM_TOTAL);
    end
    wire [16:0] first = layer_id == 3'd0 ? 17'd0 : layer_id == 3'd1 ? 17'd150 : layer_id == 3'd2 ? 17'd2550 : layer_id == 3'd3 ? 17'd50550 : 17'd60630;
    wire [K*ADDR_WIDTH-1:0] stored;
    genvar k;
    generate for (k = 0; k < K; k = k + 1) begin : LN
        wire [16:0] at = first + {1'b0, addr_bus[k*ADDR_WIDTH +: ADDR_WIDTH]};
        assign stored[k*ADDR_WIDTH +: ADDR_WIDTH] = at < N ? index[at] : 16'hFFFF;
        always @(posedge clk) if (start && at < N && (prot[at] !== vacated[k]) && !(k > 0 && addr_bus[k*ADDR_WIDTH +: ADDR_WIDTH] == 0))
            $display("[E37] ERROR: assignment bit of lane %0d differs from the array at weight %0d", k, at);
    end endgenerate
    pcm_crossbar #(.K(K), .DATA_WIDTH(DATA_WIDTH), .ADDR_WIDTH(ADDR_WIDTH), .ACC_WIDTH(ACC_WIDTH), .PCM_TOTAL(PCM_TOTAL),
                   .MULTI_CYCLE_LATENCY(MULTI_CYCLE_LATENCY), .DATA_DIR(DATA_DIR), .COMMON_DIR(COMMON_DIR)) U_PCB (
        .clk(clk), .rst_n(rst_n), .start(start), .v_bus(v_bus), .pcm_pool_addr_bus(stored), .pcm_hit_bus(~vacated),
        .enable_drift(enable_drift), .drift_t(drift_t), .mac_result(mac_result), .result_valid(result_valid));
endmodule
