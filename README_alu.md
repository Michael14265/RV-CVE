# RV32I ALU

## Current interface

`rtl/alu.sv` is a combinational, 32-bit ALU. Outputs settle after inputs
change; there is no clock, reset, or internal pipeline stage.

| Input/output | Meaning |
| --- | --- |
| `src1`, `src2` | 32-bit register operands |
| `pc` | 32-bit PC belonging to this instruction |
| `immediate` | Fully expanded 32-bit immediate from decode |
| `alu_src_a_pc` | Select PC instead of src1 |
| `alu_src_b_imm` | Select immediate instead of src2 |
| `alu_op[3:0]` | Operation code below, matching main_decoder |
| `result` | 32-bit arithmetic result or raw address/target sum |
| `branch_enable` | Enable conditional branch evaluation |
| `branch_type[5:0]` | One-hot condition: BEQ, BNE, BLT, BGE, BLTU, BGEU (bits 0–5) |
| `branch_taken` | Combinational conditional branch decision |

| Code | Operation |
| --- | --- |
| 0 | ADD |
| 1 | SUB |
| 2 | SLL |
| 3 | SLT (signed less-than) |
| 4 | SLTU (unsigned less-than) |
| 5 | XOR |
| 6 | SRL |
| 7 | SRA |
| 8 | OR |
| 9 | AND |
| 10 | COPY_B (LUI) |
| 11–15 | Zero |

Addition/subtraction wrap at 32 bits. Comparisons return exactly 0 or 1.
Shifts use only operand B bits 4:0. Arithmetic right shift preserves the
sign. SLTIU compares the already sign-extended immediate as unsigned.
Immediates are never shifted again inside the ALU.

A separate comparison path always uses the original `src1` and `src2`,
regardless of the main operand selections. Thus branch conditions are evaluated
while the main result computes PC+immediate. Equality and unsigned less-than
are shared between complementary conditions; signed less-than uses the sign
bits when signs differ and unsigned comparison otherwise. Disabled branches,
zero branch types, and multi-bit branch types return not-taken. This logic
contains no registers. Execute gates the enable with `branch && !illegal` and
registers the decision alongside the target at E2.

The old separate `sub`, `jal`, `auipc`, `use_imm`, `pc_offset`,
`pc_address`, and `PC_WIDTH` interface has been replaced. There were no
existing ALU instances to migrate. Connect decode's aligned register data,
PC, immediate, operation code, and operand-selection controls to this interface.

## Tests and synthesis

Run from the workspace root:

```sh
make -C processor test-alu test-decode
make -C processor synth-alu VIVADO=/opt/Vivado/2025.1/2025.1/Vivado/bin/vivado
```

`PART` can override the synthesis device. Reports and the checkpoint go to
`scripts/output/synth/alu/`. The synthesis helper's `--combinational` mode omits
clock constraints and timing reports; its default mode retains the clocked
fetch/decode workflow.

All five ALU cocotb tests pass: 12,688 standalone ALU vectors and 31
instruction-level integration examples. Tests cover every operation and
operand-source combination, overflow, signed boundaries, all shift amounts,
ignored upper shift bits, invalid codes, and 2,000 seeded random vectors.
The additional 3,200 branch vectors cover every 6-bit branch encoding, both
enable states, and signed/equality boundaries while also checking the target sum.
The simulation-only harness aligns inputs with the registered decoder and
checks arithmetic instructions, LUI/AUIPC, memory addresses, and branch/jump
sums. All five existing decoder, immediate, register-file, and decode-stage
tests also pass. Current word-only decode resources are recorded in `README_decode.md`.

Vivado 2025.1, `xczu2eg-sfvc784-1-e`, out-of-context synthesis:

| Resource | Usage |
| --- | ---: |
| Physical CLB LUTs | 541 (1.15% of device) |
| LUT primitive cells | 593 |
| CARRY8 | 12 |
| Flip-flops / latches | 0 / 0 |
| DSPs | 0 |
| RAMB18 / RAMB36 | 0 / 0 |

These are synthesis estimates for the ALU alone, before placement/routing.
Physical LUT count accounts for combining compatible LUT cells. No maximum
clock frequency is established: that requires surrounding pipeline registers,
real timing constraints, and implementation of the integrated design.

## RV32I coverage and efficiency

The ALU now covers all RV32I integer arithmetic and logical operations,
including the previously missing SLT/SLTU (also SLTI/SLTIU) and LUI selection.
ADD also computes memory addresses, PC-relative targets, and AUIPC results.
Multiply/divide are part of the M extension, not required for RV32I.

The following surrounding responsibilities are handled by the word-only
`vector_processor.sv` or remain limitations as described below. See
[README_scalar_core_v1.md](README_scalar_core_v1.md) for the working core.

- Connect execute's registered `branch_taken_e` and `branch_target_e` outputs
  to fetch redirection. The ALU now supplies all six conditional comparisons;
  execute keeps their decisions and targets aligned.
- Select PC+4 for JAL/JALR writeback using `writeback_sel=2`. Clear bit 0 of
  the raw JALR sum before redirecting fetch. For base RV32I without compressed
  instructions, handle misaligned taken targets; clearing bit 0 alone does
  not guarantee four-byte alignment.
- Implement word load/store access, alignment handling, pipeline hazards,
  and exception handling. The decoder now intentionally rejects LB/LH/LBU/LHU
  and SB/SH because the memory design supports only words. Full RV32I would
  require adding these accesses and byte/halfword extraction/write support.
- Add FENCE, ECALL, and EBREAK handling: the current decoder marks these
  unsupported. FENCE may need no hardware action in a suitably ordered simple
  system, but its instruction still needs legal handling. ECALL/EBREAK need
  the execution environment's trap behavior. Scalar core v1 implements EBREAK
  as a minimal debug halt, without a full trap handler. CSR instructions and FENCE.I
  belong to separate extensions and are not missing base ALU operations.

The current design is a reasonable functional ALU for this core. Its area is
small relative to this FPGA; whether it fits one execution cycle is not yet
measured. The following are candidates to measure, not promised savings:

- Add and subtract already share one explicit arithmetic expression. Signed
  and unsigned comparisons could reuse a subtraction result and carry/sign
  information; check overflow cases carefully and compare area and delay.
- Share logical/arithmetic right-shift hardware using a controlled sign bit.
  A shared left/right shifter can also reverse bits before/after shifting.
  These choices can reduce duplicated logic but add selection logic.
- Keep PC calculations on the ordinary operand-selection/add path, as now
  implemented. Avoid reintroducing dedicated adders unless parallel results
  or timing require them. A separate PC+4 writeback path remains a system need.

Any optimization should pass the same tests and be synthesized against this
current measured LUT baseline. Shift/comparison sharing across the arithmetic
and branch datapaths remains an optimization to evaluate.

## Original implementation (historical)

Preserved verbatim before decoder alignment. This is reference code, not the active implementation.

```systemverilog
module alu #(parameter PC_WIDTH = 32) (
    input [31:0] src1, src2, immediate,
    input [PC_WIDTH-1:0] pc, pc_offset,
    input [3:0] alu_op,
    output [31:0] result,
    output [PC_WIDTH-1:0] pc_address,
    input jal,
    input auipc,
    input sub,
    input use_imm
);

    localparam AUIPC_JAL = 4'd0;
    localparam ADD_SUB = 4'd1;
    localparam AND = 4'd2;
    localparam OR = 4'd3;
    localparam XOR = 4'd4;
    localparam LSL = 4'd5;
    localparam LSR = 4'd6;
    localparam ASR = 4'd7;
    localparam PC_EXT = 32 - PC_WIDTH;


    logic [31:0] operand_b;

    assign operand_b = use_imm ? immediate : src2;

    always_comb begin
        case(alu_op)
            AUIPC_JAL: result = {{PC_EXT{1'b0}},pc} + (auipc ? 32'd4 : {pc_offset,12'b0});
            ADD_SUB: result = src1 + (operand_b ^ {32{sub}}) + {31'b0, sub};
            AND: result = src1 & operand_b;
            OR: result = src1 | operand_b;
            XOR: result = src1 ^ operand_b;
            LSL: result = src1 << operand_b[4:0];
            LSR: result = src1 >> operand_b[4:0];
            ASR: result = $signed(src1) >>> operand_b[4:0];
            default: result = 32'b0;
        endcase
    end

    assign pc_address = jal ? pc + pc_offset : 
            immediate[PC_WIDTH-1:0] + src1[PC_WIDTH-1:0];

endmodule
```

The original used its own operation codes, a separate subtraction control,
and dedicated PC paths. These differed from the decoder interface. It lacked
signed/unsigned less-than and LUI selection. Its AUIPC control selected PC+4,
and its register-relative jump address did not clear bit 0.
