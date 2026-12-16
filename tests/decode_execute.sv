`default_nettype none
// Simulation-only connection of the actual two-stage decode and execute blocks.
module decode_execute (
    input wire clk, rst,
    input wire in_valid, in_fetch_fault,
    input wire [31:0] instruction, instruction_pc,
    input wire wb_wen,
    input wire [4:0] wb_rd,
    input wire [31:0] wb_data,
    output wire valid, fault, ebreak,
    output wire [31:0] pc,
    output wire [31:0] rs1_data,
    output wire [31:0] rs2_data,
    output wire [4:0] rs1,
    output wire [4:0] rs2,
    output wire [4:0] rd,
    output wire [31:0] immediate,
    output wire reg_write,
    output wire mem_read,
    output wire mem_write,
    output wire [3:0] alu_op,
    output wire alu_src_a_pc,
    output wire alu_src_b_imm,
    output wire [1:0] writeback_sel,
    output wire branch,
    output wire jump,
    output wire jalr,
    output wire [5:0] branch_type,
    output wire illegal,
    output wire branch_taken_e,
    output wire [31:0] branch_target_e,
    output wire [31:0] alu_result
);
    wire valid_d, fault_d, ebreak_d;
    wire [31:0] pc_d;
    wire [31:0] rs1_data_d;
    wire [31:0] rs2_data_d;
    wire [4:0] rs1_d;
    wire [4:0] rs2_d;
    wire [4:0] rd_d;
    wire [31:0] immediate_d;
    wire reg_write_d;
    wire mem_read_d;
    wire mem_write_d;
    wire [3:0] alu_op_d;
    wire alu_src_a_pc_d;
    wire alu_src_b_imm_d;
    wire [1:0] writeback_sel_d;
    wire branch_d;
    wire jump_d;
    wire jalr_d;
    wire [5:0] branch_type_d;
    wire illegal_d;
    decode decoder (
        .clk(clk), .rst(rst), .in_valid(in_valid), .in_fetch_fault(in_fetch_fault),
        .valid(valid_d), .fault(fault_d), .ebreak(ebreak_d),
        .instruction(instruction), .instruction_pc(instruction_pc),
        .wb_wen(wb_wen), .wb_rd(wb_rd), .wb_data(wb_data),
        .pc(pc_d),
        .rs1_data(rs1_data_d),
        .rs2_data(rs2_data_d),
        .rs1(rs1_d),
        .rs2(rs2_d),
        .rd(rd_d),
        .immediate(immediate_d),
        .reg_write(reg_write_d),
        .mem_read(mem_read_d),
        .mem_write(mem_write_d),
        .alu_op(alu_op_d),
        .alu_src_a_pc(alu_src_a_pc_d),
        .alu_src_b_imm(alu_src_b_imm_d),
        .writeback_sel(writeback_sel_d),
        .branch(branch_d),
        .jump(jump_d),
        .jalr(jalr_d),
        .branch_type(branch_type_d),
        .illegal(illegal_d)
    );
    execute execution (
        .clk(clk), .rst(rst), .in_valid(valid_d), .in_fault(fault_d), .in_ebreak(ebreak_d),
        .valid(valid), .fault(fault), .ebreak(ebreak),
        .in_pc(pc_d),
        .in_rs1_data(rs1_data_d),
        .in_rs2_data(rs2_data_d),
        .in_rs1(rs1_d),
        .in_rs2(rs2_d),
        .in_rd(rd_d),
        .in_immediate(immediate_d),
        .in_reg_write(reg_write_d),
        .in_mem_read(mem_read_d),
        .in_mem_write(mem_write_d),
        .in_alu_op(alu_op_d),
        .in_alu_src_a_pc(alu_src_a_pc_d),
        .in_alu_src_b_imm(alu_src_b_imm_d),
        .in_writeback_sel(writeback_sel_d),
        .in_branch(branch_d),
        .in_jump(jump_d),
        .in_jalr(jalr_d),
        .in_branch_type(branch_type_d),
        .in_illegal(illegal_d),
        .pc(pc),
        .rs1_data(rs1_data),
        .rs2_data(rs2_data),
        .rs1(rs1),
        .rs2(rs2),
        .rd(rd),
        .immediate(immediate),
        .reg_write(reg_write),
        .mem_read(mem_read),
        .mem_write(mem_write),
        .alu_op(alu_op),
        .alu_src_a_pc(alu_src_a_pc),
        .alu_src_b_imm(alu_src_b_imm),
        .writeback_sel(writeback_sel),
        .branch(branch),
        .jump(jump),
        .jalr(jalr),
        .branch_type(branch_type),
        .illegal(illegal),
        .branch_taken_e(branch_taken_e), .branch_target_e(branch_target_e),
        .alu_result(alu_result)
    );
endmodule
`default_nettype wire
