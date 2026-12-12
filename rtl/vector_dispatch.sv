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
    wire multiply = vector_alu_op == 3'd2;
    wire [9:0] last_cycle = rows + (multiply ? 10'd4 : 10'd3);

    assign vector_op_active = busy;
    assign vector_ren = busy && cycle < rows;
    assign vector_wen = busy && cycle >= (multiply ? 10'd5 : 10'd4);
    // E0 reads BRAM. The final edge stores P without advancing the DSP.
    assign dsp_enable = busy && cycle != 0 && cycle != last_cycle;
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
                end
            end
        end else begin
            cycle <= cycle + 1'b1;
            if (vector_ren) begin
                if (!use_scalar_a) row_a <= row_a + 1'b1;
                vector_rdaddr_b <= vector_rdaddr_b + 1'b1;
            end
            if (vector_wen) vector_wraddr <= vector_wraddr + 1'b1;
            if (cycle == last_cycle) busy <= 0;
        end
    end
endmodule
`default_nettype wire
