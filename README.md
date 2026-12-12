# Xvproc — Custom Vector ISA (V0.3)

The [vector processor](rtl/vector_processor.sv) runs software-scheduled scalar and
vector instructions. Run `make test-vector` to regenerate and execute the
[four-lane demo](programs/vector_smoke.S). See [scripts.md](scripts.md) for setup,
[scalar pipeline timing](README_scalar_core_v1.md) for dependencies and
[scratchpad details](README_vector_processor.md) for banking and lane behavior.

**Base ISA:** RV32I  
**Custom opcode:** `custom-0` (`0001011`, `0x0B`)  
**Instruction width:** 32 bits

The default synthesis target is the Digilent Cora Z7-07S
(`xc7z007sclg400-1`). Run `make synth-vector-processor` for four lanes or
`make synth-vector-processor LANES=16` for a 16-lane resource estimate.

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

## 4. Execution and scheduling

The three register-file copies deliver operands together at D2. Vector commands
advance alongside scalar execution and issue at the same edge as a scalar
memory request. An older stop prevents younger vector instructions from issuing.
Each lane uses a single DSP48E1 on the Cora Z7-07S for all six operations. Add, subtract and multiply
treat the low halves as signed 16-bit operands and return a full 32-bit result.
Subtraction computes A minus B, including scalar minus vector in `.vx`.
Bitwise results are zero-extended from 16 bits.

Software must satisfy the following constraints.

- VL resets to zero. Set a positive multiple of `LANECOUNT` before arithmetic.
  A `vsetvl` and its first arithmetic instruction can be consecutive.
- Each vector starts at a byte address divisible by `4 * LANECOUNT`.
  Every range must fit within `2048 * LANECOUNT` bytes. Keep the destination
  disjoint from both sources. The scalar in `.vx` is a value.
- Leave four intervening slots after a scalar register producer before
  consuming its result, including a vector base in the third register port.
  Keep the existing six NOPs after scalar branches and jumps.
- During a vector operation, use independent scalar computation or NOPs.
  Keep other vector commands (including `vsetvl`), scalar memory accesses,
  global requests and halt outside the busy interval. Hardware provides no
  interlocks or retries. An instruction issued to busy dispatch is lost.
  Reserved instruction encodings still fault.

Let `N = VL / LANECOUNT`. E0 is the first rising edge **after** arithmetic
issue. Each row transfers one word per lane, with consecutive reads at E0
through E(N−1). The last write still owns the scratchpad.

| Operation | First write | Last write | Intervening scalar slots before the next conflicting instruction |
|---|---|---|---|
| MUL | E5 | E(N+4) | N+5 |
| ADD, SUB, AND, OR, XOR | E4 | E(N+3) | N+4 |

For four lanes and VL=32, leave 13 slots after multiply and 12 after each
other operation. The demo fills one slot with an independent ADDI and the
rest with NOPs. It checks a chain of `vmul.vv`, `vadd.vx`, `vsub.vv`,
then exercises the other forms and changes VL to four before the last multiply.
The processor test reads all 452 input and output words after halt.

## 5. Future work

The proposed `vmacc.vv` and `vmacc.vx` encoding uses funct7 `0000110`.
It remains reserved pending DSP accumulation and reduction support. Complex
multiplication and FIR workloads are future extensions.
