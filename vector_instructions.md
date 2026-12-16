# Custom Vector Instructions

The [vector processor](rtl/vector_processor.sv) runs software-scheduled scalar
and vector instructions. Follow the [simulation setup](README.md#testing),
then run `make test-vector` to regenerate and execute the
[four-lane demo](programs/vector_smoke.S). The [scalar example](programs/scalar_control.S)
shows how to schedule register dependencies and branches. The
[scratchpad diagram](docs/vector-scratchpad.png) shows how memory banks
connect to the execution lanes.

**Base ISA:** RV32I subset\
**Custom opcode:** `custom-0` (`0001011`, `0x0B`)\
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

- `rs3` occupies bits `[11:7]`, normally used for `rd`, and is read as a third source register.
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
- Bits `[11:7]` are reserved and must be set to zero.
- `VL` is a 17-bit architectural configuration register.
- No scalar register writeback.
