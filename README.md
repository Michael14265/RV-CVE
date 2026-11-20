# Xvproc — Custom Vector ISA (V0.3)

**Base ISA:** RV32I  
**Custom opcode:** `custom-0` (`0001011`, `0x0B`)  
**Instruction width:** 32 bits

## 1. Instruction Classes

| `funct3` | Instruction |
|---|---|
| `000` | Vector-vector (`.vv`) |
| `001` | Vector-scalar (`.vx`) |
| `010` | Vector length configuration (`vsetvl`) |
| `011–111` | Reserved |

## 2. Vector Arithmetic Instructions

**R-type-shaped encoding:**

```text
 31:25    24:20  19:15  14:12  11:7    6:0
+---------+------+------+------+------+---------+
| funct7  | rs2  | rs1  |funct3| rs3  | 0001011 |
+---------+------+------+------+------+---------+
```

| `funct7` | Operation | Instructions |
|---|---|---|
| `0000000` | ADD | `vadd.vv`, `vadd.vx` |
| `0000001` | SUB | `vsub.vv`, `vsub.vx` |
| `0000010` | MUL | `vmul.vv`, `vmul.vx` |
| `0000011` | AND | `vand.vv`, `vand.vx` |
| `0000100` | OR | `vor.vv`, `vor.vx` |
| `0000101` | XOR | `vxor.vv`, `vxor.vx` |
| Others | Reserved | — |

**Register semantics:**

| Field | `.vv` | `.vx` |
|---|---|---|
| `rs1` | Source A base address | Scalar operand |
| `rs2` | Source B base address | Source B base address |
| `rs3` | Destination base address | Destination base address |

- `rs3` occupies conventional `rd` bits `[11:7]` and is read as a third source register.
- No scalar register writeback.
- Sources: lower 16 bits of each 32-bit word.
- Results: 32-bit words.
- Vector length (`VL`) determines the number of elements processed.

## 3. Vector Length Configuration

**Custom immediate encoding:**

```text
 31:15          14:12  11:7    6:0
+---------------+------+------+---------+
| imm[16:0]     | 010  | RSVD | 0001011 |
+---------------+------+------+---------+
```

**Instruction:** `vsetvl`

- `VL = zero_extend(imm[16:0])`
- Bits `[11:7]` reserved; encode as zero.
- `VL` is a 17-bit architectural configuration register.
- No scalar register writeback.

## 4. Open Decisions

- Maximum supported vector length and `VL = 0` behavior.
- Scratchpad address alignment.
- Source/destination overlap behavior.
- Out-of-range memory access behavior.
- Reset value of `VL`.
- Illegal-instruction handling.

## 5. Next Up — Multiply-Accumulate (MACC) + Complex Multiplication Instructions

Add complex multiply + multiply-accumulate instructions to support FIR filtering and similar DSP kernels.

| Proposed `funct7` | Operation | Instructions |
|---|---|---|
| `0000110` | MACC | `vmacc.vv`, `vmacc.vx` |

**Proposed operation:**

Utilize internal accumulation native to DSP slices on FPGA + final adder tree. 
3 DSP slice -> Complex multiplication FU. 


# Vector Micro-arch Plan
Two main modules, vector instr decoder, and vector op dispatch. 

1. Vector Instruction Decoder
Instructions with the custom opcode will be handled by this unit. The main difficulty here will be that the vector ops require a multi cycle 
decode, so this unit will need to, on the first cycle, output some stall and reset signals to earlier pipeline stages. On the first cycle it can still then register rs3 and the select signal for the reg mem address input, but then those value will flow back into reg mem / the decode stage instead of advancing forwards. Still should not be that complex with adding the additional signals and an extra pipeline stage with carefully timed control signals.
We'll need to make sure the signal reaches the PC before PC advances. Worst case we add this as a sep hazard detection unit in the fetch stage which 
stalls pc there.

2. Vector Control Unit
This unit will consist mainly of a FSM, and is responsible for control of the vector execution. It will dispatch carefully timed control signals for the
vector scratchpad and the DSP slices to ensure correct operation. Not entirely decided if the pipeline stalls at this stage or after the decode stall
whether we allow scalar execution, and rely on our nop insertion for now. This probably makes sense since even though if we don't want our core working
in parallel, we'll add a lot of nop instructions, it means that later we can have our scalar core working in parallel with our vector core. 

1. vector_decode.sv — Decode stage
Responsibilities:
- Decode custom vector instructions (funct3, funct7).
- Identify .vv, .vx, and vsetvl.
- Coordinate pipeline stalls and bubbles during operand dispatch.
- Select rs1/rs2, then rs3, through the register-file read-address mux.
- Forward decoded control signals and operand-capture enables to the execution controller.
2. vector_controller.sv — Execute stage
Responsibilities:
- Capture rs1 and rs2 values, followed by rs3.
- Store source/destination addresses, scalar operand, ALU opcode, and vector length.
- Maintain the element counter and execution FSM.
- Generate appropriately timed scratchpad read/write enables, bank addresses, ALU controls, and lane enables.

3. Pipeline Control
In addition, a 3rd module needs to be added, pipeline_control.sv, which will stall the pipeline appropriately (i.e when a vector instruction is detected)
and keep everything stalled until the vector execution unit signals completion. 

# Verification Plan
Large set of regression tests. Try to be as comprehensive as possible. Unit tests where appropriate, but prioritize end to end processor tests. i.e
test every instruction, expected architectural state vs actual arch state, same for vector instructions, along with getting the clean FIR filter
program running and modeling performance. 

Spend this time carefully documenting pipeline behaviour, necessary nops, timing, etc. 