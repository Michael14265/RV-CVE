# Scalar pipeline in the vector processor

`rtl/vector_processor.sv` connects fetch, decode, execute, memory, and register
writeback. It runs a word-only RV32I subset with software-inserted NOPs.
There are no dependency stalls, additional forwarding paths, or branch flushes.

## Interface and memory

| Port / parameter | Meaning |
| --- | --- |
| `clk`, `rst` | Rising-edge clock and synchronous active-high reset |
| `PROGRAM_FILE` | 512-word instruction ROM image; default `programs/vector_smoke.hex` |
| `LANECOUNT` | Default 4; passed to vector scratchpad |
| `ADDR_WIDTH` | `11 + clog2(LANECOUNT)`, default 13 |
| `global_ren`, `global_wen`, `global_rdaddr`, `global_wraddr`, `global_wdata`, `global_rdata`, `global_rvalid` | Unmodified global memory interface |
| `halted`, `fault`, `fault_pc` | Stop status; `fault_pc` identifies the offending instruction or normal EBREAK |
| `wb_wen`, `wb_rd`, `wb_data` | Register write sampled at the rising edge, excluding x0 |

[Vector dispatch](rtl/vector_dispatch.sv) drives the lanes internally.
While busy it owns the scratchpad. Otherwise an asserted global request selects
the global port, and the scalar port owns all remaining cycles. Software
schedules these accesses to avoid conflicts. The processor exposes no external
owner selector or direct lane inputs. See the [ISA and scheduling rules](README.md).

Instruction and data memories are separate address spaces, both starting at
byte address zero. Instruction ROM covers 0–2047. Default data memory covers
0–8191, using four interleaved banks and four attached DSPs. Byte addresses
0, 4, 8, 12 select banks 0, 1, 2, 3; address 16 is bank 0, row 1.
Only aligned 32-bit LW/SW accesses are supported.

Reset clears pipeline validity and stop status, resets PC to zero, and restarts
execution after release. Register-file contents other than x0 are unspecified;
programs initialize their own registers. Reset preserves data-memory contents.
No start signal or instruction-memory loading interface is required.

## Pipeline and NOP scheduling

Fetch's instruction PC is delayed through two registers alongside the ROM's
data path. Separate `pipeline_control` validity and stop-marker pipelines track each
instruction through decode and execute. Invalid fetch output is replaced by a
NOP, and invalid stages cannot cause scalar side effects.

Relative to a producer entering decode:

| Edge | Producer action |
| --- | --- |
| N | D1: register-file read and instruction decode |
| N+1 | D2: aligned operands and controls |
| N+2 | E1: execute ingress |
| N+3 | E2: registered result and branch decision |
| N+4 | Memory request; register writeback metadata/result/PC+4 |
| N+5 | Register-file write, using synchronous memory response for LW |

**Four intervening NOPs** let a dependent instruction reach D1 at N+5. The
existing register file forwards a write coinciding with its read. ALU results,
load results, and jump links all use this writeback schedule. Store data and
branch operands also require this dependency spacing.

A store followed immediately by a load of the same address works: their memory
requests occur on successive edges. Each instruction issues at most one memory
operation, so the scratchpad's same-cycle read/write collision rule is respected.

**Six NOPs after every conditional branch, JAL, or JALR** cover all younger
instructions already fetched before a redirect takes effect. They are allowed
to execute, even for a taken branch. There are no standard RISC-V architectural
delay slots; this is a software scheduling requirement of this simple pipeline.
JAL/JALR still write PC+4, so a return executes the caller's NOP padding before
reaching the continuation. These counts are tested on the connected pipeline.

## Redirects, halt, and faults

Conditional branches use execute's registered decision and target. JAL and
JALR use the aligned ALU result; JALR clears bit 0 before checking target
alignment. The writeback mux selects ALU result, loaded word, or instruction
PC+4. Redirects are accepted by fetch at the edge after E2 produces them.

EBREAK is a minimal debug halt recognized by the top, while the standalone
decoder continues to classify it as unsupported. At the stopping edge, older
writeback is allowed to finish, but the stopping instruction and younger
instructions cannot issue memory accesses, redirects, or register writes.
`halted=1, fault=0` denotes successful EBREAK completion. Reset restarts the core.

Other illegal instructions, unaligned/out-of-range scalar data addresses,
invalid taken redirect targets, and out-of-range sequential instruction fetches
stop with `halted=1, fault=1`. Address checks happen before side effects; bad
instruction addresses are tracked with a NOP instead of executing aliased ROM
contents. Untaken branch targets are ignored. There are no trap CSRs or handlers.
This is not a complete RV32I implementation: byte/halfword instructions, FENCE,
and ECALL remain unsupported.

## Programs and verification

```sh
make test-scalar-core
make synth-vector-processor
```

`scalar-programs` regenerates the assembly listings, 512-word hex ROMs, and
expected-result JSON files using a small Python encoder in
`scripts/build_scalar_programs.py`; no external RISC-V toolchain is needed.
Program sources live there; generated listings show each address and encoding.
`test-scalar-core` is included in `make test`.

The basic `scalar_smoke` program performs:

1. Set x1=5 and x2=7, then compute x3=12.
2. Store 12 at byte address 0 and load it into x4.
3. Compute x5=x4+1, store 13 at byte address 4, and load it into x6.
4. EBREAK at PC 96.

It **halts after 31 cycles** following reset release. Observed register writes
are x1=5, x2=7, x3=12, x4=12, x5=13, x6=13. Both stores are verified. The load
immediately before EBREAK completes, while instructions after EBREAK have no
side effects.

`scalar_control` tests taken and untaken versions of all six branch conditions,
a backward loop, JAL/JALR call/return, and JALR bit-0 clearing. It completes in
164 cycles. Seven fault fixtures cover illegal instructions, load/store
alignment, data range, redirect alignment/range, and sequential ROM overflow.

All **nine program tests pass**, each run twice with reset/restart. Tests use
Icarus/cocotb with AMD BRAM/DSP models, verify register writes and stores, and
check that no scalar side effects occur for 12 cycles after halt. Fetch,
decode, ALU, execute, memory, lane, and 1/2/4/8/16-lane scratchpad regressions
also pass. Simulation results are under `build/sim/scalar_*`.

## Synthesis

`make synth-vector-processor` targets the Cora Z7-07S (`xc7z007sclg400-1`).
Vivado 2025.1 reported the following out-of-context estimates for the
full processor at 100 MHz with `MACC_WIDTH=36` and the same four-lane vector smoke ROM in each build.

| Lanes | Slice LUTs | Flip-flops | CARRY4 | RAMB18E1 | DSP48E1 | Setup slack |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 1,445 | 856 | 74 | 12 | 4 | +1.937 ns |
| 16 | 2,704 | 1,552 | 194 | 36 | 16 | +1.911 ns |

Compared with the pre-VMACC builds, the four-lane core grew by 155 LUTs
and 118 FFs, and the 16-lane core by 579 LUTs and 591 FFs. Both retain
the original BRAM and DSP counts.

With the 64-tap FIR ROM instead, the four-lane build used 1,421 LUTs,
873 FFs, 78 CARRY4s, 12 RAMB18E1s and four DSP48E1s. Its setup slack was
+1.356 ns at 100 MHz. Use the same ROM when comparing different builds.

One BRAM stores instructions, three hold the register-file replicas and
each lane uses two for the scratchpad. These estimates precede placement
and routing. See [synthesis options](scripts.md) for lane and device overrides.
