`default_nettype none
// Each enabled input is an independent signed reduction. Lane 0 is the
// least-significant INPUT_WIDTH bits. Bubbles only clock the valid pipeline.
(* use_dsp = "no" *)
module adder_tree #(
    parameter integer LANECOUNT = 4,
    parameter integer INPUT_WIDTH = 36,
    parameter integer OUTPUT_WIDTH = 32
) (
    input wire clk, rst, enable,
    input wire [LANECOUNT*INPUT_WIDTH-1:0] data_in,
    output wire signed [OUTPUT_WIDTH-1:0] result,
    output wire result_valid
);
    localparam integer LEVELS = $clog2(LANECOUNT);
    localparam integer SUM_WIDTH = INPUT_WIDTH + LEVELS;
    localparam integer BUS_WIDTH = LANECOUNT * INPUT_WIDTH;
    // Each successive level uses a smaller packed prefix of the bus.
    wire [BUS_WIDTH-1:0] stage [0:LEVELS];
    wire [LEVELS:0] valid;
    assign stage[0] = data_in;
    assign valid[0] = enable && !rst;

    for (genvar level = 0; level < LEVELS; level = level + 1) begin : levels
        localparam integer W = INPUT_WIDTH + level;
        localparam integer COUNT = LANECOUNT >> (level + 1);
        reg valid_q;
        always @(posedge clk)
            if (rst) valid_q <= 0;
            else valid_q <= valid[level];
        assign valid[level+1] = valid_q;
        wire [COUNT*(W+1)-1:0] sums;
        for (genvar i = 0; i < COUNT; i = i + 1) begin : pairs
            wire signed [W-1:0] a = stage[level][2*i*W +: W];
            wire signed [W-1:0] b = stage[level][(2*i+1)*W +: W];
            reg signed [W:0] sum;
            always @(posedge clk)
                if (valid[level]) sum <= a + b;
            assign sums[i*(W+1) +: W+1] = sum;
        end
        assign stage[level+1] = sums;
    end

    // Also covers the zero-stage single-lane bypass.
    wire signed [SUM_WIDTH-1:0] full_sum = stage[LEVELS][SUM_WIDTH-1:0];
    assign result = full_sum[SUM_WIDTH-1 -: OUTPUT_WIDTH];
    assign result_valid = valid[LEVELS];

`ifndef SYNTHESIS
    initial begin
        if (LANECOUNT < 1 || (LANECOUNT & (LANECOUNT-1)) != 0)
            $fatal(1, "LANECOUNT must be a positive power of two");
        if (INPUT_WIDTH < 1 || OUTPUT_WIDTH < 1 || OUTPUT_WIDTH > SUM_WIDTH)
            $fatal(1, "Invalid reduction widths");
    end
`endif
endmodule
`default_nettype wire
