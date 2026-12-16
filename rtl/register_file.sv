`default_nettype none
// Three replicated BRAMs, three read ports, one shared write port.
// D1: synchronous reads and forwarding metadata. D2: registered outputs.
// Q: Need to go more in-depth on this later. 
module register_file (
    input wire clk,
    input wire [4:0] rs1, rs2, rs3,
    input wire wb_wen,
    input wire [4:0] wb_rd,
    input wire [31:0] wb_data,
    output reg [31:0] rs1_data, rs2_data, rs3_data
);
    (* ram_style = "block" *) reg [31:0] bank_a [0:31];
    (* ram_style = "block" *) reg [31:0] bank_b [0:31];
    (* ram_style = "block" *) reg [31:0] bank_c [0:31];
    reg [31:0] read_a, read_b, read_c;
    reg zero_a, zero_b, zero_c, bypass_a, bypass_b, bypass_c;
    reg [31:0] forward_data;
    wire write_enable = wb_wen && (wb_rd != 0);

    // The raw BRAM read value on a collision is overridden at D2.
    always @(posedge clk) begin
        if (write_enable) begin
            bank_a[wb_rd] <= wb_data;
            bank_b[wb_rd] <= wb_data;
            bank_c[wb_rd] <= wb_data;
        end
        read_a <= bank_a[rs1];
        read_b <= bank_b[rs2];
        read_c <= bank_c[rs3];
        zero_a <= (rs1 == 0);
        zero_b <= (rs2 == 0);
        zero_c <= (rs3 == 0);
        // Potential critical paths: writeback/read-address comparisons and
        // the 32-bit bypass selection below. See synthesis timing reports.
        bypass_a <= write_enable && (wb_rd == rs1);
        bypass_b <= write_enable && (wb_rd == rs2);
        bypass_c <= write_enable && (wb_rd == rs3);
        forward_data <= wb_data;
        rs1_data <= zero_a ? 32'b0 : (bypass_a ? forward_data : read_a);
        rs2_data <= zero_b ? 32'b0 : (bypass_b ? forward_data : read_b);
        rs3_data <= zero_c ? 32'b0 : (bypass_c ? forward_data : read_c);
    end
endmodule
`default_nettype wire
