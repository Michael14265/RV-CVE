`default_nettype none
// Software-scheduled scalar pipeline; no dependency stalls or branch flushes.
module scalar_core_v1 #(
    parameter PROGRAM_FILE = "programs/scalar_smoke.hex",
    parameter integer LANECOUNT = 4,
    parameter integer ADDR_WIDTH = 11 + $clog2(LANECOUNT)
) (
    input wire clk, rst,
    input wire [1:0] access_owner,
    input wire global_ren, global_wen,
    input wire [ADDR_WIDTH-1:0] global_rdaddr, global_wraddr,
    input wire [31:0] global_wdata,
    output wire [31:0] global_rdata,
    output wire global_rvalid,
    input wire vector_ren, vector_wen,
    input wire [8:0] vector_rdaddr_a, vector_rdaddr_b, vector_wraddr,
    input wire opcode,
    output reg halted, fault,
    output reg [31:0] fault_pc,
    // Register writes sampled at the rising edge, excluding x0.
    output wire wb_wen,
    output wire [4:0] wb_rd,
    output wire [31:0] wb_data
);
    wire [31:0] fetch_pc, instruction;
    reg [31:0] pc_read, instruction_pc;
    reg fetch_read_valid, instruction_valid;
    reg [3:0] valid_pipe, break_pipe, fetch_fault_pipe;
    wire e_valid = valid_pipe[3];
    wire e_break = break_pipe[3];
    wire bad_fetch = instruction_pc[1:0] != 0 || instruction_pc >= 32'd2048;
    wire [31:0] decode_instruction = instruction_valid && !bad_fetch && !halted
                                    ? instruction : 32'h00000013;
    wire [31:0] d_pc, e_pc;
    wire [31:0] d_rs1_data, e_rs1_data;
    wire [31:0] d_rs2_data, e_rs2_data;
    wire [4:0] d_rs1, e_rs1;
    wire [4:0] d_rs2, e_rs2;
    wire [4:0] d_rd, e_rd;
    wire [31:0] d_immediate, e_immediate;
    wire d_reg_write, e_reg_write;
    wire d_mem_read, e_mem_read;
    wire d_mem_write, e_mem_write;
    wire [3:0] d_alu_op, e_alu_op;
    wire d_alu_src_a_pc, e_alu_src_a_pc;
    wire d_alu_src_b_imm, e_alu_src_b_imm;
    wire [1:0] d_writeback_sel, e_writeback_sel;
    wire d_branch, e_branch;
    wire d_jump, e_jump;
    wire d_jalr, e_jalr;
    wire [5:0] d_branch_type, e_branch_type;
    wire d_illegal, e_illegal;
    wire [31:0] e_result, e_target;
    wire e_taken;
    wire [31:0] redirect_target = e_jalr ? (e_target & 32'hfffffffe) : e_target;
    wire redirect_request = e_jump || e_taken;
    wire bad_target = redirect_request && (redirect_target[1:0] != 0 || redirect_target >= 32'd2048);
    wire bad_data = (e_mem_read || e_mem_write) &&
                    (e_result[1:0] != 0 || (e_result >> ADDR_WIDTH) != 0);
    wire e_fault = fetch_fault_pipe[3] || (e_illegal && !e_break) || bad_target || bad_data;
    wire active_e = e_valid && !rst && !halted;
    wire stop_e = active_e && (e_break || e_fault);
    wire redirect = active_e && !e_break && !e_fault && redirect_request;
    wire scalar_ren = active_e && !e_break && !e_fault && e_mem_read;
    wire scalar_wen = active_e && !e_break && !e_fault && e_mem_write;
    wire [31:0] scalar_rdata;
    wire scalar_rvalid;
    reg m_valid, m_reg_write;
    reg [4:0] m_rd;
    reg [1:0] m_writeback_sel;
    reg [31:0] m_result, m_pc4;
    assign wb_rd = m_rd;
    assign wb_data = m_writeback_sel == 2'd1 ? scalar_rdata :
                     m_writeback_sel == 2'd2 ? m_pc4 : m_result;
    assign wb_wen = !rst && m_valid && m_reg_write && m_rd != 0 &&
                    (m_writeback_sel != 2'd1 || scalar_rvalid);

    fetch #(.PROGRAM_FILE(PROGRAM_FILE)) fetch_stage (
        .clk(clk), .rst(rst || halted), .branch_taken(redirect),
        .branch_target(redirect_target), .pc(fetch_pc), .instruction(instruction)
    );
    decode decode_stage (
        .clk(clk), .instruction(decode_instruction), .instruction_pc(instruction_pc),
        .wb_wen(wb_wen), .wb_rd(wb_rd), .wb_data(wb_data),
        .pc(d_pc),
        .rs1_data(d_rs1_data),
        .rs2_data(d_rs2_data),
        .rs1(d_rs1),
        .rs2(d_rs2),
        .rd(d_rd),
        .immediate(d_immediate),
        .reg_write(d_reg_write),
        .mem_read(d_mem_read),
        .mem_write(d_mem_write),
        .alu_op(d_alu_op),
        .alu_src_a_pc(d_alu_src_a_pc),
        .alu_src_b_imm(d_alu_src_b_imm),
        .writeback_sel(d_writeback_sel),
        .branch(d_branch),
        .jump(d_jump),
        .jalr(d_jalr),
        .branch_type(d_branch_type),
        .illegal(d_illegal)
    );
    execute execute_stage (
        .clk(clk),
        .in_pc(d_pc),
        .in_rs1_data(d_rs1_data),
        .in_rs2_data(d_rs2_data),
        .in_rs1(d_rs1),
        .in_rs2(d_rs2),
        .in_rd(d_rd),
        .in_immediate(d_immediate),
        .in_reg_write(d_reg_write),
        .in_mem_read(d_mem_read),
        .in_mem_write(d_mem_write),
        .in_alu_op(d_alu_op),
        .in_alu_src_a_pc(d_alu_src_a_pc),
        .in_alu_src_b_imm(d_alu_src_b_imm),
        .in_writeback_sel(d_writeback_sel),
        .in_branch(d_branch),
        .in_jump(d_jump),
        .in_jalr(d_jalr),
        .in_branch_type(d_branch_type),
        .in_illegal(d_illegal),
        .pc(e_pc),
        .rs1_data(e_rs1_data),
        .rs2_data(e_rs2_data),
        .rs1(e_rs1),
        .rs2(e_rs2),
        .rd(e_rd),
        .immediate(e_immediate),
        .reg_write(e_reg_write),
        .mem_read(e_mem_read),
        .mem_write(e_mem_write),
        .alu_op(e_alu_op),
        .alu_src_a_pc(e_alu_src_a_pc),
        .alu_src_b_imm(e_alu_src_b_imm),
        .writeback_sel(e_writeback_sel),
        .branch(e_branch),
        .jump(e_jump),
        .jalr(e_jalr),
        .branch_type(e_branch_type),
        .illegal(e_illegal),
        .alu_result(e_result), .branch_taken_e(e_taken), .branch_target_e(e_target)
    );
    vector_scratchpad #(.LANECOUNT(LANECOUNT), .ADDR_WIDTH(ADDR_WIDTH)) data_memory (
        .clk(clk), .rst(rst), .access_owner(access_owner),
        .scalar_ren(scalar_ren), .scalar_wen(scalar_wen),
        .scalar_rdaddr(e_result[ADDR_WIDTH-1:0]), .scalar_wraddr(e_result[ADDR_WIDTH-1:0]),
        .scalar_wdata(e_rs2_data), .scalar_rdata(scalar_rdata), .scalar_rvalid(scalar_rvalid),
        .global_ren(global_ren), .global_wen(global_wen),
        .global_rdaddr(global_rdaddr), .global_wraddr(global_wraddr),
        .global_wdata(global_wdata), .global_rdata(global_rdata), .global_rvalid(global_rvalid),
        .vector_ren(vector_ren), .vector_wen(vector_wen),
        .vector_rdaddr_a(vector_rdaddr_a), .vector_rdaddr_b(vector_rdaddr_b),
        .vector_wraddr(vector_wraddr), .opcode(opcode)
    );

    always @(posedge clk) begin
        // Track the ROM's two data registers without resetting BRAM contents.
        pc_read <= fetch_pc;
        instruction_pc <= pc_read;
        if (rst) begin
            halted <= 0;
            fault <= 0;
            fault_pc <= 0;
            fetch_read_valid <= 0;
            instruction_valid <= 0;
            valid_pipe <= 0;
            break_pipe <= 0;
            fetch_fault_pipe <= 0;
            m_valid <= 0;
        end else begin
            fetch_read_valid <= !halted && !stop_e;
            instruction_valid <= fetch_read_valid && !halted && !stop_e;
            valid_pipe <= {valid_pipe[2:0], instruction_valid && !halted};
            break_pipe <= {break_pipe[2:0], instruction == 32'h00100073};
            fetch_fault_pipe <= {fetch_fault_pipe[2:0], bad_fetch};
            m_valid <= active_e && !e_break && !e_fault;
            // Older writeback can commit on this edge. The stopping instruction
            // and every younger instruction are prevented from producing effects.
            if (stop_e) begin
                halted <= 1;
                fault <= e_fault;
                fault_pc <= e_pc;
                valid_pipe <= 0;
                instruction_valid <= 0;
                fetch_read_valid <= 0;
            end
            if (halted) valid_pipe <= 0;
        end
        m_reg_write <= e_reg_write;
        m_rd <= e_rd;
        m_writeback_sel <= e_writeback_sel;
        m_result <= e_result;
        m_pc4 <= e_pc + 32'd4;
    end
`ifndef SYNTHESIS
    always @(posedge clk) if (!rst && (scalar_ren || scalar_wen) && access_owner != 0)
        $fatal(1, "Scalar memory access requires scalar ownership; no arbitration is implemented");
`endif
endmodule
`default_nettype wire
