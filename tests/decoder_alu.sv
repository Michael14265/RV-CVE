`default_nettype none
// Simulation-only harness. Align operands and PC with registered decoder outputs.
module decoder_alu (
    input wire clk,
    input wire [31:0] instruction, src1, src2, pc,
    output wire branch_taken,
    output wire [31:0] result,
    output wire [1:0] writeback_sel,
    output wire branch, jump, jalr, illegal
);
    wire [31:0] immediate;
    wire [3:0] alu_op;
    wire [5:0] branch_type;
    wire alu_src_a_pc, alu_src_b_imm;
    reg [31:0] src1_q, src2_q, pc_q;
    always @(posedge clk) begin
        src1_q <= src1;
        src2_q <= src2;
        pc_q <= pc;
    end
    main_decoder decoder (
        .clk(clk), .instruction(instruction), .immediate(immediate),
        .alu_op(alu_op), .alu_src_a_pc(alu_src_a_pc), .alu_src_b_imm(alu_src_b_imm),
        .writeback_sel(writeback_sel), .branch(branch), .jump(jump),
        .jalr(jalr), .illegal(illegal), .branch_type(branch_type)
    );
    alu dut (
        .src1(src1_q), .src2(src2_q), .pc(pc_q), .immediate(immediate),
        .alu_op(alu_op), .alu_src_a_pc(alu_src_a_pc), .alu_src_b_imm(alu_src_b_imm),
        .branch_enable(branch && !illegal), .branch_type(branch_type),
        .branch_taken(branch_taken), .result(result)
    );
endmodule
`default_nettype wire
