`default_nettype none
// Combinational RV32I ALU. Operation codes match main_decoder.
// Immediates are already expanded; result also supplies address/target sums.
module alu (
    input wire [31:0] src1, src2, immediate, pc,
    input wire [3:0] alu_op,
    input wire alu_src_a_pc, alu_src_b_imm,
    input wire branch_enable,
    input wire [5:0] branch_type,
    output logic branch_taken,
    output logic [31:0] result
);
    localparam [3:0] ADD=0, SUB=1, SLL=2, SLT=3, SLTU=4,
                     XOR_OP=5, SRL=6, SRA=7, OR_OP=8, AND_OP=9, COPY_B=10;
    wire [31:0] operand_a = alu_src_a_pc ? pc : src1;
    wire [31:0] operand_b = alu_src_b_imm ? immediate : src2;
    wire subtract = alu_op == SUB;
    wire [31:0] sum = operand_a + (operand_b ^ {32{subtract}}) + {31'b0, subtract};

    // Compare original registers while the main datapath computes PC+immediate.
    wire equal_regs = src1 == src2;
    wire less_unsigned = src1 < src2;
    wire less_signed = (src1[31] != src2[31]) ? src1[31] : less_unsigned;
    always_comb begin
        branch_taken = 1'b0;
        if (branch_enable) begin
            case (branch_type)
                6'b000001: branch_taken = equal_regs;       // BEQ
                6'b000010: branch_taken = !equal_regs;      // BNE
                6'b000100: branch_taken = less_signed;      // BLT
                6'b001000: branch_taken = !less_signed;     // BGE
                6'b010000: branch_taken = less_unsigned;    // BLTU
                6'b100000: branch_taken = !less_unsigned;   // BGEU
                default: branch_taken = 1'b0;
            endcase
        end
    end

    always_comb begin
        case (alu_op)
            ADD, SUB: result = sum;
            SLL: result = operand_a << operand_b[4:0];
            SLT: result = {31'b0, $signed(operand_a) < $signed(operand_b)};
            SLTU: result = {31'b0, operand_a < operand_b};
            XOR_OP: result = operand_a ^ operand_b;
            SRL: result = operand_a >> operand_b[4:0];
            SRA: result = $signed(operand_a) >>> operand_b[4:0];
            OR_OP: result = operand_a | operand_b;
            AND_OP: result = operand_a & operand_b;
            COPY_B: result = operand_b;
            default: result = 32'b0;
        endcase
    end
endmodule
`default_nettype wire
