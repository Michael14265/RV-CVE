# Two-stage execute

`rtl/execute.sv` places an ingress register and an egress register around the
existing combinational ALU. It accepts one instruction every cycle and keeps
all decoder fields aligned with the corresponding result.

```
decode outputs -> E1 registers -> ALU -> E2 result register
                         \------------> E2 decoder-field registers
```

## Interface

Connect each decoder output to the matching execute input with an `in_`
prefix, on the same clock. Execute forwards each field under its original
name, with a 32-bit `alu_result` output and the branch outputs described below.

| Decoder field / execute output | Width | Execute input |
| --- | ---: | --- |
| `pc`, `rs1_data`, `rs2_data`, `immediate` | 32 each | Same name prefixed `in_` |
| `rs1`, `rs2`, `rd` | 5 each | Same name prefixed `in_` |
| `alu_op` | 4 | `in_alu_op` |
| `alu_src_a_pc`, `alu_src_b_imm` | 1 each | Same name prefixed `in_` |
| `reg_write`, `mem_read`, `mem_write` | 1 each | Same name prefixed `in_` |
| `writeback_sel` | 2 | `in_writeback_sel` |
| `branch`, `jump`, `jalr`, `illegal` | 1 each | Same name prefixed `in_` |
| `branch_type` | 6 | `in_branch_type` |

`clk` is the only pipeline control. There is no reset, valid, enable, stall,
or flush input, matching the current decoder. Ignore outputs until both
stages contain meaningful instructions. External control remains responsible
for startup validity, dependencies, and instruction cancellation.

The ALU consumes only registered E1 operands and controls. E2 forwards the
original register values even when the ALU selects PC or immediate instead.
This preserves store data and the original branch operands alongside the completed result.
Every control, including `illegal`, passes through unchanged. Data memory is
word-only: the decoder rejects byte/halfword instructions, and the former
`in_mem_type`/`mem_type` signals and their pipeline registers have been removed.

## Timing and integration

| Rising edge | E1 contents after edge | E2 outputs after edge |
| --- | --- | --- |
| First | Instruction A | Undefined startup contents |
| Second | Instruction B | Result and fields for A |
| Third | Instruction C | Result and fields for B |

Inputs captured at the first edge reach the output after the second edge.
All outputs hold between rising edges. Input changes after capture cannot
change that captured instruction's result.

When connected directly to the real decoder, an instruction passes through
D1, D2, E1, and E2 on four successive edges. Decode's new D2 outputs are
captured by E1 at the following edge, not at the same edge that updates D2.
The simulation-only `tests/decode_execute.sv` demonstrates the full connection.

`alu_result` is the raw ALU result, including memory-address or branch/jump
target sums. `branch_taken_e` is a one-bit E2 register containing the conditional
branch decision. `branch_target_e[31:0]` aliases the existing registered
`alu_result`, so it requires no duplicate target registers. Use the target
only when `branch_taken_e` is high. Both outputs belong to the same instruction
and remain stable between edges.

The ALU compares E1's original register operands while independently computing
PC+immediate. Execute enables the comparison only for `branch && !illegal`.
The decision is captured at E2 together with the target; no extra pipeline
stage is added. The scalar core samples the redirect in fetch at the
following edge. JAL/JALR do not assert this conditional-branch output.

Fetch integration, JALR bit-0 clearing, PC+4 generation/writeback selection,
memory access, and minimal halt/fault handling are supplied by `vector_processor.sv`,
outside this block. There is no
new stall, forwarding, or flush hardware; software schedules NOPs. The connected scalar core requires six
NOPs after branches/jumps and four between dependent instructions; see
[README_scalar_core_v1.md](README_scalar_core_v1.md).
The original ALU source remains preserved in `README_alu.md`.

## Verification

From the workspace root:

```sh
make -C processor test-execute test-alu test-decode
make -C processor synth-execute VIVADO=/opt/Vivado/2025.1/2025.1/Vivado/bin/vivado
```

`test-execute` is also included in `make test`. All 12 tests in the command
above passed: two execute tests and ten ALU/decoder tests.

The direct execute test checks 876 input vectors: every operation code,
all operand-source combinations, overflow and signed/shift boundaries, and
256 seeded random cases, and 108 directed branch cases. It checks both branch
outputs together with every forwarded field, and changes inputs
between edges to verify both register boundaries.

The integration test connects the actual decode/register-file modules to
execute. It checks the four-edge instruction path, including simultaneous
register-file write/read forwarding, stores, all branch types, jumps,
LUI/AUIPC, and illegal instructions. Every removed byte/halfword load/store
is also checked between legal word accesses to ensure no side-effect controls
reach the output for rejected instructions. Instructions and metadata change every
cycle, with the pipeline drained at the end.

Simulation results are saved under `build/sim/execute/` and
`build/sim/decode_execute/`. Vivado reports and a synthesized checkpoint are
saved under `scripts/output/synth/execute/`. `PART` and `CLOCK_PERIOD` can override the
default device and clock period.

## Measured resources and timing

Vivado 2025.1, `xczu2eg-sfvc784-1-e`, 10 ns clock, out-of-context synthesis:

| Resource | Usage |
| --- | ---: |
| Physical CLB LUTs | 529 |
| LUT primitive cells | 593 |
| Flip-flops | 361 |
| CARRY8 | 12 |
| DSPs | 0 |
| RAMB18 / RAMB36 | 0 / 0 |

The 164-bit decoder bundle is registered twice, with another 32 registers
for the ALU result and one for the branch decision: 361 flip-flops total. The longest reported internal setup
path runs from an E1 ALU-operation register to an E2 result register. Its
estimated data delay is **1.973 ns**, with **8.008 ns positive setup slack**.

These are synthesis estimates, before placement/routing. The report covers
internal registered paths; it does not establish full-system timing or maximum
clock frequency. External input/output delays and physical clock skew require
constraints and analysis when the complete processor is integrated.
