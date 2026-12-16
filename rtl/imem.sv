`default_nettype none
module imem #(
    parameter PROGRAM_FILE = "programs/fetch.hex"
) (
    input wire clk,
    input wire [31:0] address,
    output reg [31:0] instruction
);
    (* rom_style = "block" *) reg [31:0] rom [0:511];
    reg [31:0] read_q;
    initial $readmemh(PROGRAM_FILE, rom);

    // Aligned byte addresses in the first 2 KiB are the interface contract.
    // No reset on the memory data path, allowing BRAM inference.
    always @(posedge clk) begin
        read_q <= rom[address[10:2]];
        instruction <= read_q; // Q: Register stage needed here?
    end
endmodule
`default_nettype wire
