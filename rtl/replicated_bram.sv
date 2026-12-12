`default_nettype none
// Two physical 512 x 32 memories: independent synchronous reads, shared write.
module replicated_bram (
    input wire clk, rst, ren,
    input wire [8:0] rdaddr_a, rdaddr_b, wraddr,
    input wire wen,
    input wire [31:0] wdata,
    output wire [31:0] rdata_a, rdata_b
);
    wire [31:0] rd [0:1];
    assign rdata_a = rd[0];
    assign rdata_b = rd[1];
    for (genvar c = 0; c < 2; c = c + 1) begin : copy
        wire [8:0] addr = c == 0 ? rdaddr_a : rdaddr_b;
`ifdef ULTRASCALE
        RAMB18E2 #(
            .CLOCK_DOMAINS("COMMON"),
`else
        RAMB18E1 #(
            .RAM_MODE("SDP"),
`endif
            .READ_WIDTH_A(36), .READ_WIDTH_B(0),
            .WRITE_WIDTH_A(0), .WRITE_WIDTH_B(36),
            .DOA_REG(0), .DOB_REG(0),
            .WRITE_MODE_A("READ_FIRST"), .WRITE_MODE_B("READ_FIRST")
        ) ram (
            .CLKARDCLK(clk), .CLKBWRCLK(clk),
            .ENARDEN(ren && !rst), .ENBWREN(wen && !rst),
            .ADDRARDADDR({addr, 5'b0}), .ADDRBWRADDR({wraddr, 5'b0}),
`ifdef ULTRASCALE
            .ADDRENA(1'b1), .ADDRENB(1'b1), .SLEEP(1'b0),
            .DINADIN(wdata[15:0]), .DINBDIN(wdata[31:16]),
            .DINPADINP(2'b0), .DINPBDINP(2'b0),
            .DOUTADOUT(rd[c][15:0]), .DOUTBDOUT(rd[c][31:16]),
            .DOUTPADOUTP(), .DOUTPBDOUTP(),
`else
            .DIADI(wdata[15:0]), .DIBDI(wdata[31:16]),
            .DIPADIP(2'b0), .DIPBDIP(2'b0),
            .DOADO(rd[c][15:0]), .DOBDO(rd[c][31:16]),
            .DOPADOP(), .DOPBDOP(),
`endif
            .WEA(2'b0), .WEBWE({4{wen && !rst}}),
            .REGCEAREGCE(1'b0), .REGCEB(1'b0),
            .RSTRAMARSTRAM(1'b0), .RSTRAMB(1'b0),
            .RSTREGARSTREG(1'b0), .RSTREGB(1'b0)
        );
    end
`ifndef SYNTHESIS
    always @(posedge clk)
        if (!rst && ren && wen && ((wraddr == rdaddr_a) || (wraddr == rdaddr_b)))
            $fatal(1, "Scratchpad read/write collision is outside the interface contract");
`endif
endmodule
`default_nettype wire
