`default_nettype none
// Software schedules register dependencies, redirects and scratchpad ownership.
module vector_processor #(
    parameter PROGRAM_FILE = "programs/vector_smoke.hex",
    parameter integer LANECOUNT = 4,
    parameter integer ADDR_WIDTH = 11 + $clog2(LANECOUNT),
    parameter integer MACC_WIDTH = 36
) (
    input wire clk, rst,
    input wire global_ren, global_wen,
    input wire [ADDR_WIDTH-1:0] global_rdaddr, global_wraddr,
    input wire [31:0] global_wdata,
    output wire [31:0] global_rdata,
    output wire global_rvalid,
    output wire halted, fault,
    output wire [31:0] fault_pc,
    output wire wb_wen,
    output wire [4:0] wb_rd,
    output wire [31:0] wb_data
);
    wire [31:0] fetch_pc, instruction, instruction_pc, decode_instruction, redirect_target;
    wire redirect, commit;
    wire [31:0] d_pc, e_pc, d_rs1, d_rs2, d_rs3, e_rs1, e_rs2, d_imm, e_imm, e_result;
    wire [4:0] d_rd, e_rd, d_rs1_idx, d_rs2_idx;
    wire d_reg_write, e_reg_write, d_mem_read, e_mem_read, d_mem_write, e_mem_write;
    wire [3:0] d_alu_op;
    wire d_src_pc, d_src_imm, d_branch, e_taken, d_jump, e_jump, d_jalr, e_jalr;
    wire [1:0] d_wb_sel, e_wb_sel;
    wire [5:0] d_branch_type;
    wire d_illegal, e_illegal, d_vector;
    wire [2:0] d_funct3;
    wire [6:0] d_funct7;

    fetch #(.PROGRAM_FILE(PROGRAM_FILE)) fetch_stage (
        .clk(clk), .rst(rst || halted), .branch_taken(redirect),
        .branch_target(redirect_target), .pc(fetch_pc), .instruction(instruction)
    );
    pipeline_control #(.ADDR_WIDTH(ADDR_WIDTH)) control (
        .clk(clk), .rst(rst), .fetch_pc(fetch_pc), .instruction(instruction),
        .instruction_pc(instruction_pc), .decode_instruction(decode_instruction),
        .e_pc(e_pc), .e_result(e_result), .e_illegal(e_illegal),
        .e_mem_read(e_mem_read), .e_mem_write(e_mem_write),
        .e_jump(e_jump), .e_jalr(e_jalr), .e_taken(e_taken),
        .redirect(redirect), .redirect_target(redirect_target), .commit(commit),
        .halted(halted), .fault(fault), .fault_pc(fault_pc)
    );
    decode decode_stage (
        .clk(clk), .instruction(decode_instruction), .instruction_pc(instruction_pc),
        .wb_wen(wb_wen), .wb_rd(wb_rd), .wb_data(wb_data),
        .pc(d_pc), .rs1_data(d_rs1), .rs2_data(d_rs2), .rs3_data(d_rs3),
        .rs1(d_rs1_idx), .rs2(d_rs2_idx), .rd(d_rd), .immediate(d_imm),
        .reg_write(d_reg_write), .mem_read(d_mem_read), .mem_write(d_mem_write),
        .alu_op(d_alu_op), .alu_src_a_pc(d_src_pc), .alu_src_b_imm(d_src_imm),
        .writeback_sel(d_wb_sel), .branch(d_branch), .branch_type(d_branch_type),
        .jump(d_jump), .jalr(d_jalr), .illegal(d_illegal),
        .vector_valid(d_vector), .vector_funct3(d_funct3), .vector_funct7(d_funct7)
    );
    execute execute_stage (
        .clk(clk), .in_pc(d_pc), .in_rs1_data(d_rs1), .in_rs2_data(d_rs2),
        .in_rs1(d_rs1_idx), .in_rs2(d_rs2_idx), .in_rd(d_rd), .in_immediate(d_imm),
        .in_reg_write(d_reg_write), .in_mem_read(d_mem_read), .in_mem_write(d_mem_write),
        .in_alu_op(d_alu_op), .in_alu_src_a_pc(d_src_pc), .in_alu_src_b_imm(d_src_imm),
        .in_writeback_sel(d_wb_sel), .in_branch(d_branch), .in_branch_type(d_branch_type),
        .in_jump(d_jump), .in_jalr(d_jalr), .in_illegal(d_illegal),
        .pc(e_pc), .rs1_data(e_rs1), .rs2_data(e_rs2), .rd(e_rd), .immediate(e_imm),
        .reg_write(e_reg_write), .mem_read(e_mem_read), .mem_write(e_mem_write),
        .writeback_sel(e_wb_sel), .jump(e_jump), .jalr(e_jalr), .illegal(e_illegal),
        .alu_result(e_result), .branch_taken_e(e_taken)
    );

    // Align vector issue with E2. Reuse execute's registered rs1, rs2 and immediate.
    reg [42:0] vector_e1, vector_e2;
    always @(posedge clk) begin
        vector_e1 <= {d_vector, d_funct3, d_funct7, d_rs3};
        vector_e2 <= vector_e1;
    end
    wire e_vector;
    wire [2:0] e_funct3;
    wire [6:0] e_funct7;
    wire [31:0] e_rs3;
    assign {e_vector, e_funct3, e_funct7, e_rs3} = vector_e2;

    wire vector_op_active, vector_ren, vector_wen, dsp_enable, use_scalar_a;
    wire accumulate, reduce_enable;
    wire [(LANECOUNT > 1 ? $clog2(LANECOUNT) : 1)-1:0] vector_wrbank;
    wire [8:0] vector_rdaddr_a, vector_rdaddr_b, vector_wraddr;
    wire [2:0] vector_alu_op;
    wire [15:0] scalar_a;
    vector_dispatch #(.LANECOUNT(LANECOUNT)) dispatch (
        .clk(clk), .rst(rst), .valid(commit && e_vector),
        .funct3(e_funct3), .funct7(e_funct7), .immediate(e_imm[16:0]),
        .rs1(e_rs1), .rs2(e_rs2), .rs3(e_rs3),
        .vector_op_active(vector_op_active), .vector_ren(vector_ren), .vector_wen(vector_wen),
        .vector_rdaddr_a(vector_rdaddr_a), .vector_rdaddr_b(vector_rdaddr_b),
        .accumulate(accumulate), .reduce_enable(reduce_enable), .vector_wrbank(vector_wrbank),
        .vector_wraddr(vector_wraddr), .vector_alu_op(vector_alu_op),
        .dsp_enable(dsp_enable), .scalar_a(scalar_a), .use_scalar_a(use_scalar_a)
    );

    wire scalar_ren = commit && e_mem_read;
    wire scalar_wen = commit && e_mem_write;
    wire [31:0] scalar_rdata;
    wire scalar_rvalid;
    wire [1:0] owner = vector_op_active ? 2'd2 : (global_ren || global_wen) ? 2'd1 : 2'd0;
    vector_scratchpad #(.LANECOUNT(LANECOUNT), .ADDR_WIDTH(ADDR_WIDTH),
                        .MACC_WIDTH(MACC_WIDTH)) data_memory (
        .clk(clk), .rst(rst), .access_owner(owner),
        .scalar_ren(scalar_ren), .scalar_wen(scalar_wen),
        .scalar_rdaddr(e_result[ADDR_WIDTH-1:0]), .scalar_wraddr(e_result[ADDR_WIDTH-1:0]),
        .scalar_wdata(e_rs2), .scalar_rdata(scalar_rdata), .scalar_rvalid(scalar_rvalid),
        .global_ren(global_ren), .global_wen(global_wen),
        .global_rdaddr(global_rdaddr), .global_wraddr(global_wraddr),
        .global_wdata(global_wdata), .global_rdata(global_rdata), .global_rvalid(global_rvalid),
        .vector_ren(vector_ren), .vector_wen(vector_wen),
        .vector_rdaddr_a(vector_rdaddr_a), .vector_rdaddr_b(vector_rdaddr_b),
        .accumulate(accumulate), .reduce_enable(reduce_enable), .vector_wrbank(vector_wrbank),
        .vector_wraddr(vector_wraddr), .vector_alu_op(vector_alu_op),
        .dsp_enable(dsp_enable), .scalar_a(scalar_a), .use_scalar_a(use_scalar_a)
    );

    reg m_write;
    reg [4:0] m_rd;
    reg [1:0] m_wb_sel;
    reg [31:0] m_result;
    always @(posedge clk) begin
        m_write <= commit && e_reg_write && e_rd != 0;
        m_rd <= e_rd;
        m_wb_sel <= e_wb_sel;
        m_result <= e_wb_sel == 2'd2 ? e_pc + 32'd4 : e_result;
    end
    assign wb_rd = m_rd;
    assign wb_data = m_wb_sel == 2'd1 ? scalar_rdata : m_result;
    assign wb_wen = !rst && m_write && (m_wb_sel != 2'd1 || scalar_rvalid);
endmodule
`default_nettype wire
