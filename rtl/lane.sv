`default_nettype none
module lane (
    input wire clk, rst, ren,
    input wire [8:0] rdaddr_a, rdaddr_b, wraddr,
    input wire wen,
    input wire [31:0] wdata,
    input wire write_dsp,
    // NOP=0 freezes the entire DSP pipeline; MUL=1 advances it one stage.
    input wire opcode,
    output wire [31:0] rdata_a, rdata_b, result
);
    replicated_bram memory (
        .clk(clk), .rst(rst), .ren(ren),
        .rdaddr_a(rdaddr_a), .rdaddr_b(rdaddr_b), .wraddr(wraddr),
        .wen(wen), .wdata(write_dsp ? result : wdata),
        .rdata_a(rdata_a), .rdata_b(rdata_b)
    );
    wire [47:0] product;
    assign result = product[31:0];
    DSP48E2 #(
        .A_INPUT("DIRECT"), .B_INPUT("DIRECT"),
        .AREG(2), .BREG(2), .ACASCREG(2), .BCASCREG(2),
        .MREG(1), .PREG(1),
        .ADREG(0), .DREG(0), .CREG(0),
        .ALUMODEREG(0), .OPMODEREG(0), .INMODEREG(0),
        .CARRYINREG(0), .CARRYINSELREG(0),
        .AMULTSEL("A"), .BMULTSEL("B"),
        .USE_MULT("MULTIPLY"), .USE_SIMD("ONE48")
    ) dsp (
        .CLK(clk), .A({{14{rdata_a[15]}}, rdata_a[15:0]}),
        .B({{2{rdata_b[15]}}, rdata_b[15:0]}),
        .C(48'b0), .D(27'b0), .P(product),
        .OPMODE(9'b000000101), .ALUMODE(4'b0), .INMODE(5'b0),
        .CARRYINSEL(3'b0), .CARRYIN(1'b0), .CARRYCASCIN(1'b0),
        .MULTSIGNIN(1'b0), .ACIN(30'b0), .BCIN(18'b0), .PCIN(48'b0),
        .CEA1(opcode), .CEA2(opcode), .CEB1(opcode), .CEB2(opcode),
        .CEM(opcode), .CEP(opcode),
        .CEAD(1'b0), .CED(1'b0), .CEC(1'b0), .CEALUMODE(1'b0),
        .CECTRL(1'b0), .CEINMODE(1'b0), .CECARRYIN(1'b0),
        .RSTA(rst), .RSTB(rst), .RSTM(rst), .RSTP(rst),
        .RSTC(rst), .RSTD(rst), .RSTCTRL(rst), .RSTALUMODE(rst),
        .RSTINMODE(rst), .RSTALLCARRYIN(rst),
        .ACOUT(), .BCOUT(), .PCOUT(), .CARRYCASCOUT(), .CARRYOUT(),
        .MULTSIGNOUT(), .OVERFLOW(), .UNDERFLOW(),
        .PATTERNDETECT(), .PATTERNBDETECT(), .XOROUT()
    );
endmodule
`default_nettype wire
