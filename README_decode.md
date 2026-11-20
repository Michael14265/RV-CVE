# RV32I decode

`rtl/main_decoder.sv` contains the registered `main_decoder` and its
combinational `immediate_extend`. `rtl/register_file.sv` provides two read
ports using replicated BRAM. `rtl/decode.sv` combines them into the full,
two-stage decode unit. This implements a 31-instruction RV32I subset with
word-only data memory:
LW and SW are supported; LB, LH, LBU, LHU, SB, and SH are illegal, as are
FENCE, ECALL, and EBREAK. This is not a complete RV32I implementation;
ISA extensions are not supported.

## Pipeline and interface

| Stage | Register-file path | Control/PC path |
| --- | --- | --- |
| D1 | Read both BRAMs directly from instruction rs1/rs2; capture bypass metadata | Capture main-decoder outputs and instruction PC |
| D2 | Capture operand outputs, choosing forwarded data on a match | Capture every decoder output and PC once more |

There is no separate register-file input stage. An instruction stable before
D1 produces all aligned outputs just after the next rising edge, D2. One
instruction can enter every cycle. All outputs hold between rising edges.
Together with the three fetch stages, this occupies five stages of the
intended eight-stage processor. The separate `execute` module adds ingress
and egress registers, bringing fetch/decode/execute to seven stages; see
[README_execute.md](README_execute.md).

Full-stage inputs are `clk`, `instruction[31:0]`, `instruction_pc[31:0]`,
`wb_wen`, `wb_rd[4:0]`, and `wb_data[31:0]`. `instruction_pc` must belong to
the incoming instruction. Outputs `pc`, `rs1_data`, and `rs2_data` are aligned
with all controls below, the immediate, and register numbers `rs1`, `rs2`,
and `rd`. Those numbers remain the raw instruction fields; ignore fields
that an instruction does not use.

`main_decoder` alone accepts `clk` and `instruction` and produces its outputs
at D1. It does not contain the register file or PC pipeline.

Neither decode module has reset, stall, or flush inputs. Outputs are undefined
until their pipelines fill; external control must ignore invalid startup
cycles. Illegal instructions disable writes and redirects. The immediate is
zero for register arithmetic and illegal instructions.

| Output | Meaning |
| --- | --- |
| `reg_write` | Write the destination register; the register file must discard writes to x0 |
| `mem_read`, `mem_write` | Load or store request |
| `alu_src_a_pc` | Select this instruction's PC instead of rs1 as ALU input A |
| `alu_src_b_imm` | Select the immediate instead of rs2 as ALU input B |
| `writeback_sel[1:0]` | 0: ALU result; 1: load result; 2: instruction PC+4 |
| `branch` | Conditional branch; compare register values using `branch_type` |
| `jump` | Unconditional jump (JAL or JALR) |
| `jalr` | Jump uses rs1+immediate; clear bit 0 of the computed target |
| `illegal` | Unsupported or invalid instruction; all write, read, and redirect enables are disabled |

`alu_op[3:0]` has these values:

| Value | Operation |
| --- | --- |
| 0 | ADD |
| 1 | SUB |
| 2 | SLL |
| 3 | SLT (signed) |
| 4 | SLTU (unsigned) |
| 5 | XOR |
| 6 | SRL |
| 7 | SRA |
| 8 | OR |
| 9 | AND |
| 10 | Copy input B (LUI) |

Shifts use only ALU input B bits 4:0. SRAI retains its standard I-format
immediate, including the upper instruction bits; masking the shift amount
is the ALU's responsibility. SLTIU also uses a sign-extended I immediate,
then compares its value as unsigned.

`branch_type[5:0]` is one-hot: bit 0=BEQ, bit 1=BNE, bit 2=BLT,
bit 3=BGE, bit 4=BLTU, bit 5=BGEU. Nonbranches and illegal instructions
produce zero. The branch comparator uses rs1/rs2 independently while the
ALU computes PC+immediate. JAL similarly computes PC+immediate; JALR computes
rs1+immediate. Both jumps write PC+4 to rd.

Data memory supports only 32-bit LW and SW. Load/store encodings must have
funct3=2; all other widths are illegal and disable register writes, memory
requests, and redirects. There is no `mem_type` signal in decode or execute.
The ALU still computes the byte address rs1+immediate. Word alignment checks
and actual memory access belong to the later memory stage; addresses are not
rounded or converted to word indices in this pipeline.

## Immediate extension

The second module accepts `instruction[31:0]` and `imm_format[2:0]`:

| Format | Value | Result |
| --- | --- | --- |
| None | 0 | Zero |
| I | 1 | Sign-extended bits 31:20 |
| S | 2 | Sign-extended split store immediate |
| B | 3 | Sign-extended branch displacement with low zero bit |
| U | 4 | Bits 31:12 followed by twelve zeros |
| J | 5 | Sign-extended jump displacement with low zero bit |

Other format values produce zero. All immediates are byte displacements
where applicable; branch/jump shifts are already included.

## Register-file behavior

Each BRAM holds a copy of x0–x31, 32 bits per register. Both copies receive
the same write. Read addresses and writeback inputs go directly to the
memory clock edge: there is no ingress register. `wb_wen` commits `wb_data`
to `wb_rd` at that edge. Writes to x0 are discarded and x0 reads return zero.
Registers x1–x31 have no defined initial values and must be written before use.
The BRAM arrays are not reset or initialized.

A read and write to the same register at D1 returns the **new writeback
value** at D2, on either or both read ports. Match flags and the write data
are captured at D1, aligned with the raw memory read, and selected into the
output register at D2. A write on the following edge does not change that
already-captured read. This local forwarding does not resolve dependencies
on results still in earlier execution stages.

**Potential critical paths:** comparisons of writeback/read addresses into
the bypass registers, and the forwarding/zero-selection muxes into the
operand output registers. Synthesis emits `bypass_paths.rpt` for internal
forwarding paths and `register_paths.rpt` for the worst internal paths.
Input comparison timing needs upstream launch registers or external input
delays when the complete processor is integrated.

## Integration and tests

The full decode stage exports register operands and controls; it does not
implement the ALU, branch comparator, or exception handling. The separate `rtl/execute.sv` now supplies the ALU with ingress and egress
registers and forwards all decoder fields alongside its result. Memory/writeback
integration and fetch redirection are now provided by `scalar_core_v1.sv`;
see [README_scalar_core_v1.md](README_scalar_core_v1.md). Execute now registers
conditional branch decisions alongside their targets. Software is responsible
for dependency NOPs; no data-hazard handling is added.

Fetch still exposes its current PC, which runs ahead of its instruction
output. Delay that PC by the two I-mem stages before supplying
`instruction_pc`; decode then carries it through D1 and D2. This connection
is implemented in `scalar_core_v1.sv`. Redirect destinations return to
fetch's `branch_target` input.

Run `make -C processor test-fetch test-decode`. Tests cover all supported
instructions, one-hot branches, illegal encodings, immediate boundaries,
replicated memory, x0, direct writes, simultaneous read/write forwarding,
consecutive writes, and full-stage operand/control/PC alignment. Every stage
is checked for output stability between rising edges.

Run `make -C processor synth-decode synth-fetch VIVADO=/path/to/vivado`.
The reusable Tcl script checks for exactly two register-file BRAMs and one
instruction BRAM, with no DSPs. Reports go into `build/synth/decode` and
`build/synth/fetch`. `resources.txt` reports physical CLB LUTs as `LUT` and
also lists the raw primitive count as `LUT_CELLS` (two primitive cells can
share one physical LUT). Timing is an out-of-context synthesis estimate;
there is no placement/routing or full-system I/O timing constraint yet.

## Measured resources

Vivado 2025.1, `xczu2eg-sfvc784-1-e`, 10 ns clock, out-of-context synthesis:

| Module | CLB LUTs | Flip-flops | RAMB18E2 | DSPs |
| --- | ---: | ---: | ---: | ---: |
| Three-stage fetch | 32 | 32 | 1 | 0 |
| Full two-stage decode | 103 | 296 | 2 | 0 |

Decode's longest reported internal setup path runs from a register BRAM
through the operand selection to an output register: 1.364 ns data delay,
8.573 ns slack. The separately reported bypass-flag-to-output path has
0.454 ns data delay and 9.527 ns slack. These estimates do not include
upstream input timing, placement/routing, or full-system clock skew.
