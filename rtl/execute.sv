`default_nettype none
// E1 captures decode outputs; E2 captures the ALU result and aligned fields.
// Only validity is reset. The datapath advances every cycle.
module execute #(
    parameter integer ADDR_WIDTH = 13
) (
    input wire clk, rst,
    input wire in_valid, in_fault, in_ebreak,
    input wire [31:0] in_pc,
    input wire [31:0] in_rs1_data,
    input wire [31:0] in_rs2_data,
    input wire [4:0] in_rs1,
    input wire [4:0] in_rs2,
    input wire [4:0] in_rd,
    input wire [31:0] in_immediate,
    input wire in_reg_write,
    input wire in_mem_read,
    input wire in_mem_write,
    input wire [3:0] in_alu_op,
    input wire in_alu_src_a_pc,
    input wire in_alu_src_b_imm,
    input wire [1:0] in_writeback_sel,
    input wire in_branch,
    input wire in_jump,
    input wire in_jalr,
    input wire [5:0] in_branch_type,
    input wire in_illegal,
    // The vector dispatcher consumes the same E1 operands as the ALU.
    output reg [31:0] rs1_data_e1, rs2_data_e1, immediate_e1,
    output reg valid, ebreak,
    output wire fault, redirect_request,
    output wire [31:0] redirect_target,
    output reg [31:0] pc,
    output reg [31:0] rs1_data,
    output reg [31:0] rs2_data,
    output reg [4:0] rs1,
    output reg [4:0] rs2,
    output reg [4:0] rd,
    output reg [31:0] immediate,
    output reg reg_write,
    output reg mem_read,
    output reg mem_write,
    output reg [3:0] alu_op,
    output reg alu_src_a_pc,
    output reg alu_src_b_imm,
    output reg [1:0] writeback_sel,
    output reg branch,
    output reg jump,
    output reg jalr,
    output reg [5:0] branch_type,
    output reg illegal,
    output reg branch_taken_e,
    output wire [31:0] branch_target_e,
    output reg [31:0] alu_result
);
    reg valid_e1, ebreak_e1, fault_e1, fault_e2;
    reg [31:0] pc_e1;
    reg [4:0] rs1_e1;
    reg [4:0] rs2_e1;
    reg [4:0] rd_e1;
    reg reg_write_e1;
    reg mem_read_e1;
    reg mem_write_e1;
    reg [3:0] alu_op_e1;
    reg alu_src_a_pc_e1;
    reg alu_src_b_imm_e1;
    reg [1:0] writeback_sel_e1;
    reg branch_e1;
    reg jump_e1;
    reg jalr_e1;
    reg [5:0] branch_type_e1;
    reg illegal_e1;
    wire [31:0] alu_result_comb;
    wire branch_taken_comb;
    // Alias the existing E2 result register: decision and target are aligned.
    assign branch_target_e = alu_result;

    // Check E2 addresses before the processor enables any side effects.
    assign redirect_request = jump || branch_taken_e;
    assign redirect_target = jalr ? (alu_result & 32'hfffffffe) : alu_result;
    wire bad_target = redirect_request &&
                      (redirect_target[1:0] != 0 || redirect_target >= 32'd2048);
    wire bad_data = (mem_read || mem_write) &&
                    (alu_result[1:0] != 0 || (alu_result >> ADDR_WIDTH) != 0);
    assign fault = fault_e2 || bad_target || bad_data;

    alu arithmetic (
        .src1(rs1_data_e1), .src2(rs2_data_e1),
        .immediate(immediate_e1), .pc(pc_e1), .alu_op(alu_op_e1),
        .alu_src_a_pc(alu_src_a_pc_e1), .alu_src_b_imm(alu_src_b_imm_e1),
        .branch_enable(branch_e1 && !illegal_e1), .branch_type(branch_type_e1),
        .branch_taken(branch_taken_comb), .result(alu_result_comb)
    );

    always @(posedge clk) begin
        // Ingress registers: all fields belong to the same instruction.
        valid_e1 <= !rst && in_valid;
        fault_e1 <= in_fault;
        ebreak_e1 <= in_ebreak;
        pc_e1 <= in_pc;
        rs1_data_e1 <= in_rs1_data;
        rs2_data_e1 <= in_rs2_data;
        rs1_e1 <= in_rs1;
        rs2_e1 <= in_rs2;
        rd_e1 <= in_rd;
        immediate_e1 <= in_immediate;
        reg_write_e1 <= in_reg_write;
        mem_read_e1 <= in_mem_read;
        mem_write_e1 <= in_mem_write;
        alu_op_e1 <= in_alu_op;
        alu_src_a_pc_e1 <= in_alu_src_a_pc;
        alu_src_b_imm_e1 <= in_alu_src_b_imm;
        writeback_sel_e1 <= in_writeback_sel;
        branch_e1 <= in_branch;
        jump_e1 <= in_jump;
        jalr_e1 <= in_jalr;
        branch_type_e1 <= in_branch_type;
        illegal_e1 <= in_illegal;

        // Egress registers: forward original operands and controls unchanged.
        valid <= !rst && valid_e1;
        fault_e2 <= fault_e1;
        ebreak <= ebreak_e1;
        pc <= pc_e1;
        rs1_data <= rs1_data_e1;
        rs2_data <= rs2_data_e1;
        rs1 <= rs1_e1;
        rs2 <= rs2_e1;
        rd <= rd_e1;
        immediate <= immediate_e1;
        reg_write <= reg_write_e1;
        mem_read <= mem_read_e1;
        mem_write <= mem_write_e1;
        alu_op <= alu_op_e1;
        alu_src_a_pc <= alu_src_a_pc_e1;
        alu_src_b_imm <= alu_src_b_imm_e1;
        writeback_sel <= writeback_sel_e1;
        branch <= branch_e1;
        jump <= jump_e1;
        jalr <= jalr_e1;
        branch_type <= branch_type_e1;
        illegal <= illegal_e1;
        alu_result <= alu_result_comb;
        branch_taken_e <= branch_taken_comb;
    end
endmodule
`default_nettype wire
