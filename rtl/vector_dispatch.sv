`default_nettype none
// Software issues only while idle. Each read/write transfers one whole row.
module vector_dispatch #(
    parameter integer LANECOUNT = 4
) (
    input wire clk, rst, valid,
    input wire [2:0] funct3,
    input wire [6:0] funct7,
    input wire [16:0] immediate,
    input wire [31:0] rs1, rs2, rs3,
    output reg busy,
    output wire vector_op_active, vector_ren, vector_wen, dsp_enable,
    output wire accumulate, reduce_enable,
    output reg [(LANECOUNT > 1 ? $clog2(LANECOUNT) : 1)-1:0] vector_wrbank,
    output wire [8:0] vector_rdaddr_a,
    output reg [8:0] vector_rdaddr_b, vector_wraddr,
    output reg [2:0] vector_alu_op,
    output reg [15:0] scalar_a,
    output reg use_scalar_a
);
    localparam integer BANK_BITS = $clog2(LANECOUNT);
    localparam integer ROW_SHIFT = BANK_BITS + 2;
    reg [16:0] vl;
    reg [8:0] row_a;
    // A bank has 512 rows. Software guarantees a positive in-bounds VL.
    wire [9:0] rows = vl >> BANK_BITS;
    reg [9:0] cycle;
    wire macc = vector_alu_op == 3'd6;
    wire multiply = vector_alu_op == 3'd2 || macc;
    // The tree starts one edge after the last DSP update. Each level takes
    // one edge, then the selected bank consumes the registered result.
    wire [9:0] dsp_done = rows + (multiply ? 10'd4 : 10'd3);
    wire [9:0] last_cycle = dsp_done + (macc ? BANK_BITS : 0);

    assign vector_op_active = busy;
    assign vector_ren = busy && cycle < rows;
    assign vector_wen = busy && (macc ? cycle == last_cycle :
                                 cycle >= (multiply ? 10'd5 : 10'd4));
    assign dsp_enable = busy && cycle != 0 && cycle < dsp_done;
    // E4 replaces stale P with product 0, E5 onward accumulates into P.
    assign accumulate = macc && dsp_enable && cycle >= 5;
    assign reduce_enable = busy && macc && cycle == dsp_done;
    // Both BRAM replicas share ren. Avoid reading a spurious row in .vx.
    assign vector_rdaddr_a = use_scalar_a ? vector_rdaddr_b : row_a;

    always @(posedge clk) begin
        if (rst) begin
            busy <= 0;
            vl <= 0;
            vector_alu_op <= 0;
            use_scalar_a <= 0;
        end else if (!busy) begin
            if (valid) begin
                if (funct3 == 3'd2) begin
                    vl <= immediate;
                end else begin
                    busy <= 1;
                    cycle <= 0;
                    vector_alu_op <= funct7[2:0];
                    use_scalar_a <= funct3 == 3'd1;
                    scalar_a <= rs1[15:0];
                    row_a <= rs1 >> ROW_SHIFT;
                    vector_rdaddr_b <= rs2 >> ROW_SHIFT;
                    vector_wraddr <= rs3 >> ROW_SHIFT;
                    vector_wrbank <= (rs3 >> 2) & (LANECOUNT - 1);
                end
            end
        end else begin
            cycle <= cycle + 1'b1;
            if (vector_ren) begin
                if (!use_scalar_a) row_a <= row_a + 1'b1;
                vector_rdaddr_b <= vector_rdaddr_b + 1'b1;
            end
            if (vector_wen && !macc) vector_wraddr <= vector_wraddr + 1'b1;
            if (cycle == last_cycle) busy <= 0;
        end
    end
endmodule
`default_nettype wire
