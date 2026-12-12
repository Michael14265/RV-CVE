`default_nettype none
// Word-interleaved scratchpad. External addresses are local byte addresses;
// FU addresses are rows within each lane's own bank. See README_vector_processor.md.
module vector_scratchpad #(
    parameter integer LANECOUNT = 4,
    parameter integer ADDR_WIDTH = 11 + $clog2(LANECOUNT),
    parameter integer MACC_WIDTH = 36
) (
    input wire clk, rst,
    // 0=scalar, 1=global, 2=attached FUs, 3=idle.
    input wire [1:0] access_owner,
    input wire scalar_ren, scalar_wen,
    input wire [ADDR_WIDTH-1:0] scalar_rdaddr, scalar_wraddr,
    input wire [31:0] scalar_wdata,
    output wire [31:0] scalar_rdata,
    output reg scalar_rvalid,
    input wire global_ren, global_wen,
    input wire [ADDR_WIDTH-1:0] global_rdaddr, global_wraddr,
    input wire [31:0] global_wdata,
    output wire [31:0] global_rdata,
    output reg global_rvalid,
    input wire vector_ren, vector_wen,
    input wire [8:0] vector_rdaddr_a, vector_rdaddr_b, vector_wraddr,
    input wire dsp_enable, use_scalar_a, accumulate, reduce_enable,
    input wire [(LANECOUNT > 1 ? $clog2(LANECOUNT) : 1)-1:0] vector_wrbank,
    input wire [15:0] scalar_a,
    input wire [2:0] vector_alu_op
);
    localparam [1:0] SCALAR=0, GLOBAL=1, FU=2;
    localparam integer BANK_BITS = $clog2(LANECOUNT);
    localparam integer BANK_WIDTH = LANECOUNT > 1 ? BANK_BITS : 1;
    wire external_owner = access_owner == SCALAR || access_owner == GLOBAL;
    wire fu_owner = access_owner == FU;
    wire external_ren = external_owner && (access_owner == GLOBAL ? global_ren : scalar_ren);
    wire external_wen = external_owner && (access_owner == GLOBAL ? global_wen : scalar_wen);
    wire [ADDR_WIDTH-1:0] rdaddr = access_owner == GLOBAL ? global_rdaddr : scalar_rdaddr;
    wire [ADDR_WIDTH-1:0] wraddr = access_owner == GLOBAL ? global_wraddr : scalar_wraddr;
    wire [31:0] wdata = access_owner == GLOBAL ? global_wdata : scalar_wdata;
    // The mask also handles LANECOUNT=1 without zero-width part selects.
    wire [BANK_WIDTH-1:0] read_bank = (rdaddr >> 2) & (LANECOUNT - 1);
    wire [BANK_WIDTH-1:0] write_bank = (wraddr >> 2) & (LANECOUNT - 1);
    reg [BANK_WIDTH-1:0] return_bank;
    always @(posedge clk) begin
        if (rst) begin
            return_bank <= 0;
            scalar_rvalid <= 0;
            global_rvalid <= 0;
        end else begin
            scalar_rvalid <= access_owner == SCALAR && scalar_ren;
            global_rvalid <= access_owner == GLOBAL && global_ren;
            if (external_ren) return_bank <= read_bank;
        end
    end

    wire [8:0] read_a = fu_owner ? vector_rdaddr_a : (rdaddr >> (2 + BANK_BITS));
    // External reads use the same row on both replicas; inactive FU inputs
    // must neither affect reads nor trigger the memory's collision check.
    wire [8:0] read_b = fu_owner ? vector_rdaddr_b : read_a;
    wire [8:0] write_addr = fu_owner ? vector_wraddr : (wraddr >> (2 + BANK_BITS));
    wire [31:0] bank_data [0:LANECOUNT-1];
    // The registered valid flags identify the recipient, independent of the
    // current owner. Data is unspecified when that recipient's valid is low.
    assign scalar_rdata = bank_data[return_bank];
    assign global_rdata = bank_data[return_bank];
    wire macc = vector_alu_op == 3'd6;
    wire logic_op = vector_alu_op >= 3 && vector_alu_op <= 5;
    wire [LANECOUNT*MACC_WIDTH-1:0] partials;
    wire [31:0] reduced;
    wire reduced_valid;
    adder_tree #(.LANECOUNT(LANECOUNT), .INPUT_WIDTH(MACC_WIDTH)) reduction (
        .clk(clk), .rst(rst), .enable(fu_owner && reduce_enable),
        .data_in(partials), .result(reduced), .result_valid(reduced_valid)
    );

    // Reuse the external write-data path for the single-word reduction.
    wire [31:0] shared_data = fu_owner ? reduced : wdata;
    for (genvar b = 0; b < LANECOUNT; b = b + 1) begin : banks
        wire signed [47:0] dsp_result;
        assign partials[b*MACC_WIDTH +: MACC_WIDTH] = dsp_result[MACC_WIDTH-1:0];
        wire [31:0] formatted = logic_op ? {16'b0, dsp_result[15:0]} : dsp_result[31:0];
        wire fu_wen = vector_wen && (!macc || (reduced_valid && vector_wrbank == b));
        lane unit (
            .clk(clk), .rst(rst),
            .ren(fu_owner ? vector_ren : (external_ren && read_bank == b)),
            .rdaddr_a(read_a), .rdaddr_b(read_b), .wraddr(write_addr),
            .wen(fu_owner ? fu_wen : (external_wen && write_bank == b)),
            .wdata(fu_owner && !macc ? formatted : shared_data),
            .accumulate(accumulate), .dsp_enable(fu_owner && dsp_enable),
            .vector_alu_op(vector_alu_op), .use_scalar_a(use_scalar_a), .scalar_a(scalar_a),
            .rdata_a(bank_data[b]), .rdata_b(), .result(dsp_result)
        );
    end
`ifndef SYNTHESIS
    initial begin
        if (MACC_WIDTH < 1 || MACC_WIDTH > 48 || MACC_WIDTH + BANK_BITS < 32)
            $fatal(1, "MACC_WIDTH must fit P and produce at least 32 sum bits");
        if (LANECOUNT < 1 || (LANECOUNT & (LANECOUNT - 1)) != 0)
            $fatal(1, "LANECOUNT must be a positive power of two");
        if (ADDR_WIDTH != 11 + $clog2(LANECOUNT))
            $fatal(1, "ADDR_WIDTH must match the scratchpad capacity");
    end
    always @(posedge clk) if (!rst) begin
        if ((external_ren && rdaddr[1:0] != 0) || (external_wen && wraddr[1:0] != 0))
            $fatal(1, "External addresses must be word aligned");
    end
`endif
endmodule
`default_nettype wire
