`default_nettype none
// D1: main decoder + synchronous RF read. D2: aligned controls + RF outputs.
module decode (
    input wire clk, rst,
    input wire in_valid, in_fetch_fault,
    input wire [31:0] instruction, instruction_pc,
    input wire wb_wen,
    input wire [4:0] wb_rd,
    input wire [31:0] wb_data,
    output reg valid, fault, ebreak,
    output reg [31:0] pc,
    output wire [31:0] rs1_data, rs2_data, rs3_data,
    output reg vector_valid,
    output reg [2:0] vector_funct3,
    output reg [6:0] vector_funct7,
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
    output reg illegal
);
    reg [31:0] pc_d1;
    reg valid_d1, fetch_fault_d1, ebreak_d1;
    wire [4:0] rs1_d1;
    wire [4:0] rs2_d1;
    wire [4:0] rd_d1;
    wire [31:0] immediate_d1;
    wire reg_write_d1;
    wire mem_read_d1;
    wire mem_write_d1;
    wire [3:0] alu_op_d1;
    wire alu_src_a_pc_d1;
    wire alu_src_b_imm_d1;
    wire [1:0] writeback_sel_d1;
    wire branch_d1;
    wire jump_d1;
    wire jalr_d1;
    wire [5:0] branch_type_d1;
    wire illegal_d1, vector_valid_d1;
    wire [2:0] vector_funct3_d1;
    wire [6:0] vector_funct7_d1;
    main_decoder control (
        .clk(clk), .instruction(instruction),
        .rs1(rs1_d1),
        .rs2(rs2_d1),
        .rd(rd_d1),
        .immediate(immediate_d1),
        .reg_write(reg_write_d1),
        .mem_read(mem_read_d1),
        .mem_write(mem_write_d1),
        .alu_op(alu_op_d1),
        .alu_src_a_pc(alu_src_a_pc_d1),
        .alu_src_b_imm(alu_src_b_imm_d1),
        .writeback_sel(writeback_sel_d1),
        .branch(branch_d1),
        .jump(jump_d1),
        .jalr(jalr_d1),
        .branch_type(branch_type_d1),
        .vector_valid(vector_valid_d1),
        .vector_funct3(vector_funct3_d1), .vector_funct7(vector_funct7_d1),
        .illegal(illegal_d1)
    );
    register_file registers (
        .clk(clk), .rs1(instruction[19:15]), .rs2(instruction[24:20]), .rs3(instruction[11:7]),
        .wb_wen(wb_wen), .wb_rd(wb_rd), .wb_data(wb_data),
        .rs1_data(rs1_data), .rs2_data(rs2_data), .rs3_data(rs3_data)
    );
    always @(posedge clk) begin
        valid_d1 <= !rst && in_valid;
        valid <= !rst && valid_d1;
        fetch_fault_d1 <= in_fetch_fault;
        ebreak_d1 <= instruction == 32'h00100073;
        ebreak <= ebreak_d1;
        // The main decoder treats EBREAK as unsupported. It halts normally.
        fault <= fetch_fault_d1 || (illegal_d1 && !ebreak_d1);
        vector_valid <= vector_valid_d1;
        vector_funct3 <= vector_funct3_d1;
        vector_funct7 <= vector_funct7_d1;
        pc_d1 <= instruction_pc;
        pc <= pc_d1;
        rs1 <= rs1_d1;
        rs2 <= rs2_d1;
        rd <= rd_d1;
        immediate <= immediate_d1;
        reg_write <= reg_write_d1;
        mem_read <= mem_read_d1;
        mem_write <= mem_write_d1;
        alu_op <= alu_op_d1;
        alu_src_a_pc <= alu_src_a_pc_d1;
        alu_src_b_imm <= alu_src_b_imm_d1;
        writeback_sel <= writeback_sel_d1;
        branch <= branch_d1;
        jump <= jump_d1;
        jalr <= jalr_d1;
        branch_type <= branch_type_d1;
        illegal <= illegal_d1;
    end
endmodule
`default_nettype wire
