`default_nettype none
// Software issues only while idle. Each read/write transfers one whole row.
module vector_dispatch #(
    parameter integer LANECOUNT = 4
) (
    input wire clk, rst, valid,
    input wire [2:0] funct3,
    input wire [6:0] funct7,
    input wire [16:0] immediate,
    input wire [31:0] rs1, rs2, rs3,
    output logic busy,
    output logic vector_op_active, vector_ren, vector_wen, dsp_enable,
    output logic accumulate, reduce_enable,
    output logic [(LANECOUNT > 1 ? $clog2(LANECOUNT) : 1)-1:0] vector_wrbank,
    output logic [8:0] vector_rdaddr_a,
    output logic [8:0] vector_rdaddr_b, vector_wraddr,
    output logic [2:0] vector_alu_op,
    output logic [15:0] scalar_a,
    output logic use_scalar_a
);
    localparam integer BANK_BITS = $clog2(LANECOUNT);
    localparam integer ROW_SHIFT = BANK_BITS + 2;
    typedef enum logic {IDLE, EXECUTE} state_t;
    state_t state;
    logic [16:0] vl;
    // Edge to prepare next. The outputs already hold the current request.
    logic [9:0] next_edge;
    logic final_write;

    assign busy = state == EXECUTE;
    assign vector_op_active = busy;

    wire set_vl = funct3 == 3'd2;
    wire macc = vector_alu_op == 3'd6;
    wire multiply = vector_alu_op == 3'd2 || macc;
    // A bank has 512 rows. Software guarantees a positive in-bounds VL.
    wire [9:0] rows = vl >> BANK_BITS;
    wire [9:0] dsp_done = rows + (multiply ? 10'd4 : 10'd3);
    wire [9:0] last_edge = dsp_done + (macc ? BANK_BITS : 0);

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            vl <= 0;
            vector_alu_op <= 0;
            use_scalar_a <= 0;
            final_write <= 0;
            vector_ren <= 0;
            vector_wen <= 0;
            dsp_enable <= 0;
            accumulate <= 0;
            reduce_enable <= 0;
        end else if (state == IDLE) begin
            if (valid && set_vl) begin
                vl <= immediate;
            end else if (valid) begin
                // Issue at E2. The scratchpad samples the first row on the next edge (E0).
                state <= EXECUTE;
                next_edge <= 1;
                vector_ren <= 1;
                vector_alu_op <= funct7[2:0];
                use_scalar_a <= funct3 == 3'd1;
                scalar_a <= rs1[15:0];
                // Both replicas share ren. Mirror B on port A for .vx.
                vector_rdaddr_a <= (funct3 == 3'd1 ? rs2 : rs1) >> ROW_SHIFT;
                vector_rdaddr_b <= rs2 >> ROW_SHIFT;
                vector_wraddr <= rs3 >> ROW_SHIFT;
                vector_wrbank <= (rs3 >> 2) & (LANECOUNT - 1);
            end
        end else if (final_write) begin
            // The current write still owns the port. Accept commands next edge.
            state <= IDLE;
            final_write <= 0;
            vector_ren <= 0;
            vector_wen <= 0;
            dsp_enable <= 0;
            accumulate <= 0;
            reduce_enable <= 0;
        end else begin
            next_edge <= next_edge + 1'b1;
            vector_ren <= next_edge < rows;
            dsp_enable <= next_edge < dsp_done;
            // P is initialized at E4. The tree starts after the final DSP update.
            accumulate <= macc && next_edge >= 10'd5 && next_edge < dsp_done;
            reduce_enable <= macc && next_edge == dsp_done;
            final_write <= next_edge == last_edge;
            vector_wen <= macc ? next_edge == last_edge
                               : next_edge >= (multiply ? 10'd5 : 10'd4);

            if (vector_ren) begin
                vector_rdaddr_a <= vector_rdaddr_a + 1'b1;
                vector_rdaddr_b <= vector_rdaddr_b + 1'b1;
            end
            if (vector_wen) vector_wraddr <= vector_wraddr + 1'b1;
        end
    end
endmodule
`default_nettype wire
