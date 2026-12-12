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
| `0000110` | MACC reduction | `vmacc.vv`, `vmacc.vx` |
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
Each lane uses a single DSP48E1 on the Cora Z7-07S for all seven operations. Add, subtract and multiply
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

Let `N = VL / LANECOUNT` and `L = log2(LANECOUNT)`. E0 is the first rising edge **after** arithmetic
issue. Each row transfers one word per lane, with consecutive reads at E0
through E(N−1). The last write still owns the scratchpad.

| Operation | First write | Last write | Intervening scalar slots before the next conflicting instruction |
|---|---|---|---|
| MUL | E5 | E(N+4) | N+5 |
| MACC | E(N+4+L) | E(N+4+L) | N+5+L |
| ADD, SUB, AND, OR, XOR | E4 | E(N+3) | N+4 |

For four lanes and VL=32, leave 13 slots after multiply and 12 after each
other elementwise operation. The demo fills one slot with an independent ADDI and the
rest with NOPs. It checks a chain of `vmul.vv`, `vadd.vx`, `vsub.vv`,
then exercises the other forms and changes VL to four before the last multiply.
The processor test reads all 452 input and output words after halt.

## 5. VMACC and the 64-tap FIR

`vmacc.vv rs3, rs1, rs2` computes a fresh signed dot product over VL pairs.
`vmacc.vx` broadcasts the low 16 bits of rs1. Both write **one word** to the
word-aligned scratchpad byte address in rs3. This address may select any
bank. The destination word must be outside the source ranges. No previous
destination value or DSP state contributes.

Each lane accumulates in its DSP's signed 48-bit P register. Software must
choose a compile-time `MACC_WIDTH` (default 36, maximum 48) large enough for
each final lane sum. The tree interprets the low `MACC_WIDTH` bits as signed,
so a partial that does not fit wraps. A conservative width for full-scale
signed 16-bit operands is `32 + ceil(log2(N))`. Each level adds one bit.
The total width must be at least 32 bits. The result is the top 32 bits of
the final sum, equivalent to an arithmetic right shift by
`MACC_WIDTH + L - 32`. Negative values round toward minus infinity.

Run `make test-vmacc` to generate and simulate [fir64.S](programs/fir64.S).
The four-lane ROM stores 68 samples (newest first) and 64 coefficients.
Two windows four samples apart produce consecutive output words. The ROM
also exercises a scalar broadcast, a single row, ordinary multiply before
VMACC and ordinary add afterward.

| Edge | Four lanes, VL=64 |
|---|---|
| E0–E15 | Read 16 rows of samples and taps |
| E4 | Initialize each P register with the first valid product |
| E5–E19 | Accumulate the next 15 products per DSP |
| E20 | Register two signed 37-bit pair sums |
| E21 | Register the signed 38-bit sum |
| E22 | Store bits `[37:6]` to one bank, completing 23 busy cycles |

The [processor test](tests/test_vmacc.py) compares every running P value
against Python, checks the full sum, verifies the scalar loads and reads
back all inputs, results and guard words. Its first FIR window sums to
−26,775,117,971 and writes −418,361,219 at byte address 532. The next writes
−413,756,415 at 536. See `build/sim/fir64/fir_readback.csv` after running the
test and [adder tree measurements](README_vector_processor.md#reduction-tree).
