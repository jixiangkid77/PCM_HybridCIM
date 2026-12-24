//============================================================
// e37_count.v   (P2R-E37: number of set bits below every lane of a step)
//============================================================
// pre[k] = number of set bits in mask[k-1:0], k = 0..24, and n = the number
// of all 25. Groups of five lanes are counted side by side and the group
// sums are added in two levels, so no count runs through all lanes.
//
// Place  : rtl/e37/
//============================================================
`timescale 1ns/1ps
module e37_count (input wire [24:0] mask, output wire [124:0] pre, output wire [4:0] n);
    wire [2:0] in5 [0:4][0:5];                       // set bits below lane j of group g; [5]: of the whole group
    wire [4:0] below [0:4];                          // set bits in the groups before g
    genvar g, j;
    generate
        for (g = 0; g < 5; g = g + 1) begin : G
            wire [4:0] m = mask[5*g +: 5];
            assign in5[g][0] = 3'd0;
            assign in5[g][1] = {2'd0, m[0]};
            assign in5[g][2] = {1'b0, m[1] & m[0], m[1] ^ m[0]};
            assign in5[g][3] = {1'b0, (m[2] & m[1]) | (m[2] & m[0]) | (m[1] & m[0]), m[2] ^ m[1] ^ m[0]};
            assign in5[g][4] = in5[g][2] + {1'b0, m[3] & m[2], m[3] ^ m[2]};
            assign in5[g][5] = in5[g][3] + {1'b0, m[4] & m[3], m[4] ^ m[3]};
            for (j = 0; j < 5; j = j + 1) begin : L
                assign pre[5*(5*g+j) +: 5] = below[g] + {2'd0, in5[g][j]};
            end
        end
    endgenerate
    wire [3:0] g01 = {1'b0, in5[0][5]} + {1'b0, in5[1][5]};
    wire [3:0] g23 = {1'b0, in5[2][5]} + {1'b0, in5[3][5]};
    assign below[0] = 5'd0;
    assign below[1] = {2'd0, in5[0][5]};
    assign below[2] = {1'b0, g01};
    assign below[3] = {1'b0, g01} + {2'd0, in5[2][5]};
    assign below[4] = {1'b0, g01} + {1'b0, g23};
    assign n        = below[4] + {2'd0, in5[4][5]};
endmodule
