`default_nettype none
module lane (
    input wire clk, rst, ren,
    input wire [8:0] rdaddr_a, rdaddr_b, wraddr,
    input wire wen,
    input wire [31:0] wdata,
    input wire accumulate,
    input wire dsp_enable, use_scalar_a,
    input wire [15:0] scalar_a,
    input wire [2:0] vector_alu_op,
    output wire [31:0] rdata_a, rdata_b,
    output wire signed [47:0] result
);
    replicated_bram memory (
        .clk(clk), .rst(rst), .ren(ren),
        .rdaddr_a(rdaddr_a), .rdaddr_b(rdaddr_b), .wraddr(wraddr),
        .wen(wen), .wdata(wdata),
        .rdata_a(rdata_a), .rdata_b(rdata_b)
    );
    // The operation is held for a complete vector, including pipeline drain.
    localparam [2:0] ADD=0, SUB=1, MUL=2, AND_OP=3, OR_OP=4, XOR_OP=5, MACC=6;
    wire [15:0] lhs = use_scalar_a ? scalar_a : rdata_a[15:0];
    wire [15:0] rhs = rdata_b[15:0];
    wire multiply = vector_alu_op == MUL || vector_alu_op == MACC;

    // MUL uses A * B. Otherwise X=A:B carries sign-extended rhs and
    // Z=C carries lhs, so DSP subtraction (Z-X) preserves operand order.
    wire [29:0] a = multiply ? {{14{lhs[15]}}, lhs} : {30{rhs[15]}};
    wire [17:0] b = {{2{rhs[15]}}, rhs};
    reg [15:0] lhs_q;
    // One external stage plus CREG matches the two A/B input stages.
    always @(posedge clk)
        if (rst) lhs_q <= 0;
        else if (dsp_enable) lhs_q <= lhs;
    wire [47:0] c = {{32{lhs_q[15]}}, lhs_q};

    reg [8:0] opmode;
    reg [3:0] alumode;
    always @* begin
        opmode = 9'b00_011_00_11; // W=0, Z=C, Y=0, X=A:B
        alumode = 4'b0000;
        case (vector_alu_op)
            ADD: alumode = 4'b0000;
            SUB: alumode = 4'b0011;
            MUL: opmode = 9'b00_000_01_01;
            // First product overwrites P. Subsequent products select Z=P.
            MACC: opmode = accumulate ? 9'b00_010_01_01 : 9'b00_000_01_01;
            AND_OP: alumode = 4'b1100;
            OR_OP: begin
                opmode = 9'b00_011_10_11; // Y=all ones
                alumode = 4'b1100;
            end
            XOR_OP: alumode = 4'b0100;
            default: opmode = 0;
        endcase
    end
`ifdef ULTRASCALE
    DSP48E2 #(
        .AMULTSEL("A"), .BMULTSEL("B"),
`else
    DSP48E1 #(
`endif
        .A_INPUT("DIRECT"), .B_INPUT("DIRECT"),
        .AREG(2), .BREG(2), .ACASCREG(2), .BCASCREG(2),
        .MREG(1), .PREG(1),
        .ADREG(0), .DREG(0), .CREG(1),
        .ALUMODEREG(0), .OPMODEREG(0), .INMODEREG(0),
        .CARRYINREG(0), .CARRYINSELREG(0),
        .USE_MULT("DYNAMIC"), .USE_SIMD("ONE48")
    ) dsp (
        .CLK(clk), .A(a), .B(b), .C(c), .P(result),
`ifdef ULTRASCALE
        .D(27'b0), .OPMODE(opmode), .XOROUT(),
`else
        // The E2-only W mux is always zero for the supported operations.
        .D(25'b0), .OPMODE(opmode[6:0]),
`endif
        .ALUMODE(alumode), .INMODE(5'b0),
        .CARRYINSEL(3'b0), .CARRYIN(1'b0), .CARRYCASCIN(1'b0),
        .MULTSIGNIN(1'b0), .ACIN(30'b0), .BCIN(18'b0), .PCIN(48'b0),
        .CEA1(dsp_enable), .CEA2(dsp_enable), .CEB1(dsp_enable), .CEB2(dsp_enable),
        .CEM(dsp_enable), .CEP(dsp_enable),
        .CEAD(1'b0), .CED(1'b0), .CEC(dsp_enable), .CEALUMODE(1'b0),
        .CECTRL(1'b0), .CEINMODE(1'b0), .CECARRYIN(1'b0),
        .RSTA(rst), .RSTB(rst), .RSTM(rst), .RSTP(rst),
        .RSTC(rst), .RSTD(rst), .RSTCTRL(rst), .RSTALUMODE(rst),
        .RSTINMODE(rst), .RSTALLCARRYIN(rst),
        .ACOUT(), .BCOUT(), .PCOUT(), .CARRYCASCOUT(), .CARRYOUT(),
        .MULTSIGNOUT(), .OVERFLOW(), .UNDERFLOW(),
        .PATTERNDETECT(), .PATTERNBDETECT()
    );
endmodule
`default_nettype wire
