`default_nettype none
// Track the two ROM stages and four decode/execute stages. No interlocks.
module pipeline_control #(
    parameter integer ADDR_WIDTH = 13
) (
    input wire clk, rst,
    input wire [31:0] fetch_pc, instruction,
    input wire [31:0] e_pc, e_result,
    input wire e_illegal, e_mem_read, e_mem_write, e_jump, e_jalr, e_taken,
    output reg [31:0] instruction_pc,
    output wire [31:0] decode_instruction, redirect_target,
    output wire redirect, commit,
    output reg halted, fault,
    output reg [31:0] fault_pc
);
    reg [31:0] pc_read;
    reg fetch_read_valid, instruction_valid;
    reg [3:0] valid_pipe, break_pipe, fetch_fault_pipe;
    wire bad_fetch = instruction_pc[1:0] != 0 || instruction_pc >= 32'd2048;
    assign decode_instruction = instruction_valid && !bad_fetch && !halted
                              ? instruction : 32'h00000013;

    wire e_break = break_pipe[3];
    wire redirect_request = e_jump || e_taken;
    assign redirect_target = e_jalr ? (e_result & 32'hfffffffe) : e_result;
    wire bad_target = redirect_request && (redirect_target[1:0] != 0 || redirect_target >= 32'd2048);
    wire bad_data = (e_mem_read || e_mem_write) &&
                    (e_result[1:0] != 0 || (e_result >> ADDR_WIDTH) != 0);
    wire e_fault = fetch_fault_pipe[3] || (e_illegal && !e_break) || bad_target || bad_data;
    wire active_e = valid_pipe[3] && !rst && !halted;
    assign commit = active_e && !e_break && !e_fault;
    assign redirect = commit && redirect_request;

    always @(posedge clk) begin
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
        end else if (active_e && (e_break || e_fault)) begin
            // Older writeback can commit on this edge. Discard younger work.
            halted <= 1;
            fault <= e_fault;
            fault_pc <= e_pc;
            valid_pipe <= 0;
            instruction_valid <= 0;
            fetch_read_valid <= 0;
        end else if (!halted) begin
            fetch_read_valid <= 1;
            instruction_valid <= fetch_read_valid;
            valid_pipe <= {valid_pipe[2:0], instruction_valid};
            break_pipe <= {break_pipe[2:0], instruction == 32'h00100073};
            fetch_fault_pipe <= {fetch_fault_pipe[2:0], bad_fetch};
        end
    end
endmodule
`default_nettype wire
