//============================================================
// e38_rom_sim.v   (P2R-E38: simulation model of a ROM macro with its access time and protocol)
//============================================================
// Pins and image of rtl/e9/e9_rom.v (+e9_rom=<image>, 384 words per macro, the parking word
// at address 383). The word appears T_ACC after the rise of the clock, about as long
// as the longest access simulated after layout (reports/e38/rom), and stands until the clock
// falls; at any other time the outputs change with every read, so a word that is taken too
// early or too late is wrong. With +power, for the power runs, they are at the precharged
// level (ones) instead, and the word appears T_TT after the edge; with +unknown, for a
// four-state simulator, they are x until 2 ns before the word is taken. A line with ERROR for
//   - a select that is high at the rise of the clock, that rises other than one cycle after
//     it, or that falls before it;
//   - an address that changes from one cycle before the rise to the fall of the clock;
//   - a clock that is high for other than 50 ns or low for less than 90 ns before a lookup
//     or 50 ns before a parking read;
//   - a macro whose last word has a zero bit and that is neither read again nor parked
//     within T_PARK.
//============================================================
`timescale 1ns/1ps
`ifndef E38_ROM_TOL
 `define E38_ROM_TOL 0.1
`endif
module e9_rom #(
    parameter integer MACRO  = 0,
    parameter integer NWORDS = 2688,
    parameter real    T_ACC  = 32.0,
    parameter real    T_TT   = 16.3,
    parameter real    T_PARK = 700.0,
    parameter real    TOL    = `E38_ROM_TOL   // ns that the edges at the pins may be off, for netlists with delays
)(
    input  wire        clk0,
    input  wire        cs0,
    input  wire [8:0]  addr0,
    output reg  [39:0] dout0
);
    /*verilator tracing_off*/                 // the waveform holds the pins only
    reg [39:0] img [0:NWORDS-1];
    reg [39:0] other;
    reg [8*512-1:0] fname;
    reg     power, unknown;
    integer i;
    initial begin
        for (i = 0; i < NWORDS; i = i + 1) img[i] = {40{1'b1}};
        if ($value$plusargs("e9_rom=%s", fname)) $readmemh(fname, img);
        else $display("E38: ERROR ROM macro %0d without an image", MACRO);
        power = $test$plusargs("power"); unknown = $test$plusargs("unknown");
        other = 40'h5a5a5a5a5a ^ MACRO;
        dout0 = power ? {40{1'b1}} : other;
    end
    real      t_rise = 0.0, t_fall = -1.0e9, t_addr = -1.0e9;
    reg [8:0] a_lat = 0;
    reg       zero = 0, ready = 0;            // ready: from the first rise on
    task fault(input [8*48-1:0] what); $display("E38: ERROR %0t: ROM macro %0d: %0s", $time, MACRO, what); endtask
    task idle; begin other = {other[38:0], other[39] ^ other[20]} ^ 40'h1; dout0 = power ? {40{1'b1}} : unknown ? 40'hxx_xxxx_xxxx : other; end endtask

    always @(posedge clk0) begin
        t_rise = $realtime; a_lat = addr0; ready = 1'b1;
        if (cs0 !== 1'b0) fault("select high at the rise of the clock");
        if (t_rise - t_addr < 10.0 - TOL) fault("address not stable for one cycle before the clock");
        if (t_rise - t_fall < (addr0 == 9'd383 ? 50.0 : 90.0) - TOL) fault("clock low for too short a time");
        #1 idle;
    end
    always @(posedge cs0) if (ready && (clk0 !== 1'b1 || $realtime - t_rise < 10.0 - TOL || $realtime - t_rise > 10.0 + TOL)) fault("select not one cycle after the clock");
    always @(negedge cs0) if (ready) begin #0.5; if (clk0 === 1'b1) fault("select falls before the clock"); end
    always @(addr0) begin t_addr = $realtime; if (ready && clk0 === 1'b1) fault("address changes while the clock is high"); end
    always @(posedge clk0) begin : acc
        real tr;
        tr = $realtime;
        #(power ? T_TT : unknown ? 48.0 : T_ACC);
        if (t_rise == tr && clk0 === 1'b1 && cs0 === 1'b1) begin dout0 = img[MACRO * 384 + a_lat]; zero = ~&dout0; end
        else fault("clock or select low before the word is there");
    end
    always @(negedge clk0) if (ready) begin
        t_fall = $realtime;
        if (t_fall - t_rise < 50.0 - TOL || t_fall - t_rise > 50.0 + TOL) fault("clock not high for 50 ns");
        #1 idle;
    end
    always @(negedge clk0) if (ready && a_lat != 9'd383) begin : park
        real tf;
        tf = $realtime;
        #(T_PARK);
        if (t_fall == tf && zero && clk0 !== 1'b1) fault("not parked");
    end
endmodule
