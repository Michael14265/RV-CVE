`default_nettype none
module fetch #(
    parameter PROGRAM_FILE = "programs/fetch.hex"
) (
    input wire clk,
    input wire rst,
    input wire branch_taken,
    input wire [31:0] branch_target,
    output reg [31:0] pc,
    output reg [31:0] instruction_pc,
    output reg valid,
    output wire fetch_fault,
    output wire [31:0] instruction
);
    wire [31:0] next_pc = branch_taken ? branch_target : pc + 32'd4;
    // This is also the register at the mux output.
    always @(posedge clk)
        if (rst) pc <= 32'b0;
        else pc <= next_pc;

    // Match the two ROM registers. Redirects let earlier reads drain.
    reg [31:0] pc_read;
    reg read_valid;
    always @(posedge clk) begin
        pc_read <= pc;
        instruction_pc <= pc_read;
        read_valid <= !rst;
        valid <= !rst && read_valid;
    end

    wire [31:0] rom_instruction;
    imem #(.PROGRAM_FILE(PROGRAM_FILE)) memory (
        .clk(clk), .address(pc), .instruction(rom_instruction)
    );

    // Keep a bad fetch valid so its PC reaches E2 without executing aliased ROM data.
    assign fetch_fault = valid && (instruction_pc[1:0] != 0 || instruction_pc >= 32'd2048);
    assign instruction = valid && !fetch_fault ? rom_instruction : 32'h00000013;
endmodule
`default_nettype wire
