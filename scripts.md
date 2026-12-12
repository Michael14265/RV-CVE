# Synthesis and test scripts

Run these commands from the repository root.

## Synthesize the vector processor

With Vivado on `PATH`, run the vector processor at 100 MHz.

```sh
python3 scripts/synth.py vector_processor --clock-mhz 100
```

This builds the four-lane vector processor with the checked-in smoke ROM. The default
device is the Cora Z7-07S Zynq-7000 `xc7z007sclg400-1` (XC7Z007S-1CLG400C). The script limits Vivado to
one thread for `vector_processor` by default. Use `--threads 2` to raise the limit for a run.
The Make target regenerates the ROM and checks the expected BRAM and DSP counts.
Run `make synth-vector-processor PYTHON=python3` and add `SYNTH_THREADS=2` to override
the limit there.

To synthesize the full processor with 16 lanes, run either command below.

```sh
make synth-vector-processor LANES=16
python3 scripts/synth.py vector_processor --lanes 16
```

Run `make synth-adder-tree` for the standalone 4/8/16-lane width sweep.
To reproduce one configuration, select its input width explicitly. The
processor accepts the same option for the width of each DSP partial sum.

```sh
python3 scripts/synth.py adder_tree --lanes 8 --input-width 35
make synth-vector-processor LANES=16 MACC_WIDTH=34
make fir-program
python3 scripts/synth.py vector_processor --program programs/fir64.hex
```

The Make target checks for one DSP per lane and `4 + 2 * LANES` BRAMs.
The bundled ROM is scheduled for four lanes. Other lane counts use the same
ROM for resource comparisons. Use a program scheduled for the chosen lane
count before running it on hardware.

The default RTL, Icarus models and Yosys mapping use 7-series primitives.
For the previous UltraScale+ Vivado target, use
`make synth-vector-processor PART=xczu2eg-sfvc784-1-e`. The Tcl backend
selects the E2 primitives for that device.

Each run prints its output directory under `scripts/output/synth/vector_processor/`.

| File | What to look for |
| --- | --- |
| `utilization.rpt` | LUTs, registers, BRAM, and DSPs used and available |
| `utilization_hierarchical.rpt` | Resource usage by module instance |
| `resources.txt` | Compact counts. Expect 12 BRAMs and 4 DSPs for the default vector build. |
| `timing_summary.rpt` | Setup and hold slack. Negative slack indicates a violation. |
| `register_paths.rpt` | Detailed timing paths. `bypass_paths.rpt` is also written when matching forwarding registers are present. |
| `clock.xdc`, `synth.dcp`, `vivado.log` | Applied clock constraint, synthesized checkpoint, and diagnostic log |

Timing is an out-of-context estimate before placement and routing, without
board-level I/O constraints. Combinational runs omit clock and timing files.

Pass the RTL module name even if it differs from the filename.
For example, `vector_scratchpad` lives in `rtl/vector_mem.sv`.

```sh
python3 scripts/synth.py vector_scratchpad --clock-mhz 150
python3 scripts/synth.py alu --combinational
python3 scripts/synth.py --help
```

Clocked runs default to 100 MHz on `clk`. Use `--clock-port` for another clock
input, `--part` for a different device, or `--vivado /path/to/vivado` if Vivado
is outside PATH. Use `--program PATH` to change the ROM for `vector_processor`,
`fetch`, or `imem`. The existing `make synth-*` targets also assert expected
resource counts. They accept `PART` and `VIVADO` overrides, plus
`CLOCK_PERIOD` in nanoseconds for clocked tops.

## Run simulations

Install Icarus Verilog and set up the pinned cocotb environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tests/requirements.txt
```

The runners look for Vivado on PATH. To override model discovery, set `XILINX_VERILOG` to the Vivado
`data/verilog/src` directory containing `glbl.v` and `unisims/`.
Mapped and density tests also require Yosys on PATH.

```sh
# export XILINX_VERILOG=/path/to/Vivado/data/verilog/src
make test
```

| Command | Cocotb files under `tests/` and coverage |
| --- | --- |
| `make test-fetch` | `test_fetch.py` checks ROM sequencing, resets, and redirects. |
| `make test-decode` | `test_main_decoder.py`, `test_immediate.py`, `test_register_file.py`, and `test_decode.py` cover encodings, immediate formats, forwarding, and decode alignment. |
| `make test-alu` | `test_alu.py` and `test_decoder_alu.py` cover operations, shifts, branches, randomized inputs, and decoder integration. |
| `make test-execute` | `test_execute.py` and `test_decode_execute.py` check pipeline data and metadata alignment. |
| `make test-scalar-core` | `test_scalar_core.py` covers smoke and control flow, seven fault cases, and reset/restart. |
| `make test-vector` | Tests dispatch at five lane counts and runs the 12 elementwise forms on the four-lane processor. |
| `make test-adder-tree` | Checks signed growth, truncation, valid timing, reset and bubbles, including the single-lane bypass. |
| `make test-vmacc` | Regenerates the FIR ROM and verifies both VMACC forms on the four-lane processor. |
| `make test-rtl` | `test_memory.py`, `test_lane.py`, and `test_scratchpad.py` cover replicated memory, lane multiply/writeback, and scratchpads at 1, 2, 4, 8, and 16 lanes. |
| `make test-mapped` | `test_scratchpad.py` runs against Yosys-mapped netlists at all five lane counts. |
| `make test-density` | `test_density.py` measures the four-lane multiply workload in RTL and mapped simulation. |

To run a single scratchpad configuration and write a waveform:

```sh
.venv/bin/python scripts/sim.py scratchpad --lanes 4 --vcd
```

Find `results.xml` under `build/sim/<configuration>/`. The example writes
`build/sim/scratchpad_4/wave.vcd`. Use `make synth` to generate Yosys-mapped
netlists and resource JSON under `build/synth/` before invoking mapped or
density simulations directly. Use `make scalar-programs` to regenerate the
checked-in scalar program fixtures with the Python encoder.
