# Minimal RV32I fetch

`rtl/fetch.sv` selects either `pc + 4` or the already-computed
`branch_target` when `branch_taken` is high. The PC register captures this
selection every rising clock edge. Synchronous active-high `rst` takes
priority and sets the PC to zero.

The interface is `clk`, `rst`, `branch_taken`, `branch_target[31:0]`,
`pc[31:0]`, and `instruction[31:0]`. The PC output is the current fetch
address, not the address associated with the delayed instruction output.
There are no stalls, valid bits, or branch flushes. Downstream logic must
ignore old instructions following a branch or reset.

## Pipeline

| Edge | Action for an address captured in PC at E0 |
| --- | --- |
| E0 | PC captures the next-PC mux output |
| E1 | Synchronous ROM read captures the instruction at PC |
| E2 | I-mem output register presents the instruction |

One instruction emerges every cycle after startup. Following reset release,
the instruction at address zero appears on the second rising edge. I-mem
has no reset; its pipeline keeps running during reset and initially has
undefined outputs. The PC advances to 4 on the first edge after reset
release while the ROM reads the previous PC value, zero. There is no separate
I-mem input register. Fetch contains three register stages in total.

`rtl/imem.sv` is a 512 x 32 synchronous ROM initialized using `$readmemh`.
`PROGRAM_FILE` selects a hex file containing 512 instruction words, one per
line, starting at address zero. The default is `programs/fetch.hex`, relative
to the tool's working directory. The supplied runners use an absolute path.
`programs/fetch.S` documents the sample arithmetic/countdown program; the
remaining ROM entries are NOPs. Fetch does not execute these instructions.

Addresses must be four-byte aligned and within 0–2047. The ROM uses bits
10:2; other bits are ignored, so unsupported addresses alias into the ROM.
The 32-bit PC wraps naturally on overflow. There is no compressed-instruction
support. ROM and data registers are unreset and the array carries
`rom_style = "block"` to infer BRAM. Vivado may absorb registers into the
BRAM or optimize constant instruction bits while preserving behavior.

## Run

From the repository root:

```sh
make -C processor test-fetch
make -C processor synth-fetch VIVADO=/opt/Vivado/2025.1/2025.1/Vivado/bin/vivado
```

The cocotb scoreboard checks each cycle against the loaded image, including
sequential reads, forward/backward branches, consecutive branches, reset
priority, pipeline draining, and the final ROM word. It uses Icarus and the
existing `processor/.venv` environment. Override `PYTHON` if needed.

The reusable synthesis script accepts a module and any list of SystemVerilog
sources. The top must expose a clock called `clk`. For example, from
`processor/`:

```sh
vivado -mode batch -nojournal -source scripts/synth_resources.tcl -tclargs \
  -top fetch -part xczu2eg-sfvc784-1-e -period 10 -out build/synth/fetch \
  -generic PROGRAM_FILE=/absolute/path/to/programs/fetch.hex \
  -require_bram 1 -require_no_dsp 1 -- rtl/fetch.sv rtl/imem.sv
```

Repeat `-generic NAME=VALUE` for additional parameter overrides. The BRAM
and no-DSP checks are optional and default off for other designs.
`make synth-fetch` enables both. Make variables `PART` and `CLOCK_PERIOD`
override the default part and 10 ns period.

Reports, a clock constraint, resource counts, and the synthesized checkpoint
are written under `processor/build/synth/fetch/`. This is out-of-context
synthesis, without placement/routing or board I/O constraints. Timing is
an estimate for internal clocked paths, not a board-level timing guarantee.

Validated with cocotb 1.9.2/Icarus and Vivado 2025.1 on
`xczu2eg-sfvc784-1-e`: the shortened fetch test passes. Synthesis of the
supplied image uses 32 CLB LUTs, 32 flip-flops, 4 CARRY8 cells,
1 RAMB18E2, and 0 DSPs. Vivado absorbs the memory output register into BRAM.
Resource counts can change with the program image.
