`default_nettype none
module fetch #(
    parameter PROGRAM_FILE = "programs/fetch.hex"
) (
    input wire clk,
    input wire rst,
    input wire branch_taken,
    input wire [31:0] branch_target,
    output reg [31:0] pc,
    output wire [31:0] instruction
);
    wire [31:0] next_pc = branch_taken ? branch_target : pc + 32'd4;
    // This is also the register at the mux output.
    always @(posedge clk)
        if (rst) pc <= 32'b0;
        else pc <= next_pc;

    imem #(.PROGRAM_FILE(PROGRAM_FILE)) memory (
        .clk(clk), .address(pc), .instruction(instruction)
    );
endmodule
`default_nettype wire
