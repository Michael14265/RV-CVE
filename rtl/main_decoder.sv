`default_nettype none
// RV32I subset: word-only memory accesses; no FENCE, ECALL, or EBREAK.
// Encoding definitions and downstream responsibilities: README_decode.md.
module main_decoder (
    input wire clk,
    input wire [31:0] instruction,
    output reg [4:0] rs1, rs2, rd,
    output reg [31:0] immediate,
    output reg reg_write, mem_read, mem_write,
    output reg [3:0] alu_op,
    output reg alu_src_a_pc, alu_src_b_imm,
    output reg [1:0] writeback_sel,
    output reg branch, jump, jalr,
    output reg [5:0] branch_type,
    output reg vector_valid,
    output reg [2:0] vector_funct3,
    output reg [6:0] vector_funct7,
    output reg illegal
);
    localparam [3:0] ADD=0, SUB=1, SLL=2, SLT=3, SLTU=4,
                     XOR_OP=5, SRL=6, SRA=7, OR_OP=8, AND_OP=9, COPY_B=10;
    localparam [2:0] NONE=0, I_IMM=1, S_IMM=2, B_IMM=3, U_IMM=4, J_IMM=5;
    localparam [1:0] WB_ALU=0, WB_MEM=1, WB_PC4=2;
    wire [6:0] opcode = instruction[6:0];
    wire [2:0] funct3 = instruction[14:12];
    wire [6:0] funct7 = instruction[31:25];
    reg [2:0] imm_format;
    wire [31:0] immediate_d;
    reg reg_write_d, mem_read_d, mem_write_d;
    reg [3:0] alu_op_d;
    reg alu_src_a_pc_d, alu_src_b_imm_d;
    reg [1:0] writeback_sel_d;
    reg branch_d, jump_d, jalr_d;
    reg [5:0] branch_type_d;
    reg illegal_d;
    immediate_extend extend (.instruction(instruction), .imm_format(imm_format),
                             .immediate(immediate_d));

    // Egress stage: all fields belong to the same sampled instruction.
    // No reset or enable; every rising edge captures a new decode result.
    // Q: Should we add appendixes that make it more clear what each reg does? i.e _o for outputs
    // Q: Should we use always_comb and always_ff instead of @?
    always @(posedge clk) begin
        rs1 <= instruction[19:15];
        rs2 <= instruction[24:20];
        rd <= instruction[11:7];
        vector_valid <= opcode == 7'h0b && !illegal_d;
        vector_funct3 <= funct3;
        vector_funct7 <= funct7;

        immediate <= opcode == 7'h0b && funct3 == 2 && !illegal_d
                   ? {15'b0, instruction[31:15]} : immediate_d; // Q: More efficient way to do this?
        reg_write <= reg_write_d;
        mem_read <= mem_read_d;
        mem_write <= mem_write_d;
        alu_op <= alu_op_d;
        alu_src_a_pc <= alu_src_a_pc_d;
        alu_src_b_imm <= alu_src_b_imm_d;
        writeback_sel <= writeback_sel_d;
        branch <= branch_d;
        jump <= jump_d;
        jalr <= jalr_d;
        branch_type <= branch_type_d;
        illegal <= illegal_d;
    end

    always @* begin
        reg_write_d=0; mem_read_d=0; mem_write_d=0;
        alu_op_d=ADD; alu_src_a_pc_d=0; alu_src_b_imm_d=0;
        writeback_sel_d=WB_ALU;
        branch_d=0; jump_d=0; jalr_d=0; branch_type_d=0;
        imm_format=NONE; illegal_d=0; // Q: Is illegal_d worth checking based on my "simplify hw by pushing checking to compiler / programmer responsibility?"
        case (opcode)
            7'h0b: begin // Xvproc. The rd field names a third source.
                case (funct3)
                    0, 1: illegal_d = funct7 > 6;
                    2: illegal_d = instruction[11:7] != 0;
                    default: illegal_d = 1;
                endcase
            end
            7'b0110111: begin // LUI // Q: Replace Raw opcodes from RiscV with an enum or similar?
                reg_write_d=1; alu_op_d=COPY_B; alu_src_b_imm_d=1; imm_format=U_IMM;
            end
            7'b0010111: begin // AUIPC
                reg_write_d=1; alu_src_a_pc_d=1; alu_src_b_imm_d=1; imm_format=U_IMM;
            end
            7'b1101111: begin // JAL: ALU computes target, writeback uses PC+4.
                reg_write_d=1; jump_d=1; writeback_sel_d=WB_PC4;
                alu_src_a_pc_d=1; alu_src_b_imm_d=1; imm_format=J_IMM;
            end
            7'b1100111: begin // JALR: target logic must clear ALU result bit 0.
                reg_write_d=1; jump_d=1; jalr_d=1; writeback_sel_d=WB_PC4;
                alu_src_b_imm_d=1; imm_format=I_IMM;
                if (funct3 != 0) illegal_d=1;
            end
            7'b1100011: begin // Branch comparator uses rs1/rs2; ALU computes target.
                branch_d=1;
                alu_src_a_pc_d=1; alu_src_b_imm_d=1; imm_format=B_IMM;
                case (funct3)
                    3'b000: branch_type_d=6'b000001;
                    3'b001: branch_type_d=6'b000010;
                    3'b100: branch_type_d=6'b000100;
                    3'b101: branch_type_d=6'b001000;
                    3'b110: branch_type_d=6'b010000;
                    3'b111: branch_type_d=6'b100000;
                    default: illegal_d=1;
                endcase
            end
            7'b0000011: begin // LW only (Q: Wait so we don't support hw or byte accesses? Doest this mean we don't implement RiscV properly?)
                reg_write_d=1; mem_read_d=1; writeback_sel_d=WB_MEM;
                alu_src_b_imm_d=1; imm_format=I_IMM;
                if (funct3 != 3'b010) illegal_d=1;
            end
            7'b0100011: begin // SW only
                mem_write_d=1; alu_src_b_imm_d=1; imm_format=S_IMM;
                if (funct3 != 3'b010) illegal_d=1;
            end
            7'b0010011: begin // Immediate arithmetic and shifts.
                reg_write_d=1; alu_src_b_imm_d=1; imm_format=I_IMM;
                case (funct3)
                    3'b000: alu_op_d=ADD;
                    3'b010: alu_op_d=SLT;
                    3'b011: alu_op_d=SLTU;
                    3'b100: alu_op_d=XOR_OP;
                    3'b110: alu_op_d=OR_OP;
                    3'b111: alu_op_d=AND_OP;
                    3'b001: begin
                        alu_op_d=SLL;
                        if (funct7 != 0) illegal_d=1;
                    end
                    3'b101: begin
                        if (funct7 == 0) alu_op_d=SRL;
                        else if (funct7 == 7'b0100000) alu_op_d=SRA;
                        else illegal_d=1;
                    end
                endcase
            end
            7'b0110011: begin // Register arithmetic and shifts.
                reg_write_d=1;
                case (funct3)
                    3'b000: alu_op_d=(funct7 == 7'b0100000) ? SUB : ADD;
                    3'b001: alu_op_d=SLL;
                    3'b010: alu_op_d=SLT;
                    3'b011: alu_op_d=SLTU;
                    3'b100: alu_op_d=XOR_OP;
                    3'b101: alu_op_d=(funct7 == 7'b0100000) ? SRA : SRL;
                    3'b110: alu_op_d=OR_OP;
                    3'b111: alu_op_d=AND_OP;
                endcase
                if (funct7 != 0 && !(funct7 == 7'b0100000 &&
                    (funct3 == 3'b000 || funct3 == 3'b101))) illegal_d=1;
            end
            default: illegal_d=1;
        endcase
        // Illegal instructions cannot modify architectural state or redirect PC.
        if (illegal_d) begin
            reg_write_d=0; mem_read_d=0; mem_write_d=0;
            alu_op_d=ADD; alu_src_a_pc_d=0; alu_src_b_imm_d=0;
            writeback_sel_d=WB_ALU;
            branch_d=0; jump_d=0; jalr_d=0; branch_type_d=0;
            imm_format=NONE;
        end
    end
endmodule

// Q: Separate file?
// Standard RV32I I/S/B/U/J reconstruction, including branch/jump low zero bit.
module immediate_extend (
    input wire [31:0] instruction,
    input wire [2:0] imm_format,
    output reg [31:0] immediate
);
    always @* begin
        case (imm_format)
            3'd1: immediate={{20{instruction[31]}}, instruction[31:20]};
            3'd2: immediate={{20{instruction[31]}}, instruction[31:25], instruction[11:7]};
            3'd3: immediate={{19{instruction[31]}}, instruction[31], instruction[7],
                             instruction[30:25], instruction[11:8], 1'b0};
            3'd4: immediate={instruction[31:12], 12'b0};
            3'd5: immediate={{11{instruction[31]}}, instruction[31], instruction[19:12],
                             instruction[20], instruction[30:21], 1'b0};
            default: immediate=32'b0;
        endcase
    end
endmodule
`default_nettype wire
