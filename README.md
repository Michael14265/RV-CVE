# RV-CVE: An FPGA-Optimized RISC-V Processor with a Custom Vector Engine

## Overview
This repo contains the RTL for an FPGA-optimized RISC-V processor.
Its custom vector engine and [vector instructions](vector_instructions.md)
use the FPGA's native resources to exploit data-level parallelism (DLP).

## Project Motivation
This project grew out of my initial attempts to recreate the eGPU,
described by Martin Langhammer in a series of papers, and implement
an 802.11 RX chain using several of these cores in parallel. As I
understand it, the goal of the eGPU is to exploit DLP at high clock
frequencies while using as few FPGA resources as possible. This
efficiency could allow a large number of cores to fit on a single
FPGA, increasing its computational capacity.

While implementing various 802.11 RX kernels on my version of
the eGPU, I found that the programs spent a substantial amount of
time on sequential operations that made poor use of the GPU's
resources. At the same time, I was reading about vector architectures
and how the RISC-V instruction set architecture (ISA) supports
custom instructions for domain-specific architectures (DSAs).

This led me to investigate an alternative architecture with four
design goals.

1. **Extend the RISC-V ISA.**

   One hurdle I've seen to the adoption of DSAs is that users often
   have to learn new programming models and architectural concepts.
   Some of this is inevitable, as significant performance improvements
   often require new approaches to long-standing problems. Building
   on an established ISA like RISC-V makes the processor more familiar
   to programmers and provides a starting point for future compiler
   support.

2. **Use vector execution to exploit DLP.**

   One of the main difficulties I encountered with the GPU programming
   model was the amount of sequential work in many 802.11 RX algorithms.
   Vector processors typically pair a scalar datapath with a vector
   execution engine, which seemed like a good way to handle both the
   sequential and parallel parts of these algorithms.

3. **Combine the processor's data memory with a vector scratchpad.**

   This is one of the more distinctive features of the design.
   Other architectures, such as the VectorBlox MXP, also use a vector
   scratchpad with multiple execution lanes. For the DSP applications
   I'm interested in, the key challenge is sustaining the required
   throughput. For example, an 802.11 RX chain with a sample rate of
   20 MSPS must process 20 million samples per second.

   A conventional vector processor with a separate vector register
   file requires vector loads and stores to move data between memory
   and registers. Longer programs can spread this overhead across
   many arithmetic operations. For short, application-specific
   programs, I wanted to investigate whether the vector execution
   unit could avoid these instructions by operating directly on
   data in memory.

4. **Minimize LUT usage.**

   This goal stems largely from Langhammer's emphasis on minimizing
   the area of soft processors so that more cores fit on a single
   FPGA. Since LUT availability can limit the number of cores before
   BRAM or DSP resources run out, this design makes extensive use of
   BRAMs and DSP slices.

   In particular, connecting a BRAM-based memory with two read ports
   and one write port (2R1W) directly to a DSP slice allows each
   lane to pipeline operand reads, computation and writeback. Some
   LUTs are still needed for multiplexing and control.

## Micro-architecture
The scalar core is based on
[Minimum RISC-V: Maximum FPGA Efficiency](https://arxiv.org/abs/2610.21552)
by Martin Langhammer, Bogdan Pasca and Gregg Baeckler. The authors
extend the standard five-stage pipeline to eight stages to support
higher clock frequencies. The abundance of registers in FPGAs keeps
the additional hardware cost low.

![Processor pipeline showing the scalar datapath, vector dispatch unit and shared scratchpad](docs/processor.png)

The main changes to the scalar core are the addition of a vector
dispatch unit and the replacement of conventional data memory with
a vector scratchpad and execution unit. The decode stage forwards
the decoded instruction to the dispatch unit. Three read ports on
the register file supply the values of `rs1`, `rs2` and `rs3`.
The dispatch unit stores the vector length and generates control
signals for the vector execution unit and scratchpad when it
accepts a vector instruction.

![Four-lane vector scratchpad showing the memory banks, DSP slices and reduction tree](docs/vector-scratchpad.png)

The diagram above shows the vector memory and execution unit.
Each lane consists of a replicated BRAM bank connected directly
to a DSP slice. The scalar core can access the entire interleaved
memory array, while each DSP slice reads from and writes to its
own bank. Input and output vectors must therefore start on row
boundaries determined by the number of lanes.

This alignment requirement simplifies the design and reduces the
need for a crossbar or alignment network. As discussed in
[Banked Memories for Soft SIMT Processors](https://arxiv.org/abs/2503.24132),
crossbars and hazard handling can account for much of the LUT
usage as the number of banks increases.

The right side of the diagram shows the adder tree used by the
`VMACC` instruction for operations such as FIR filtering. Each DSP
slice natively supports multiply-accumulate operations, so the
adder tree only needs to combine the lanes' partial sums.

## Testing
Testing was done with cocotb and Icarus Verilog. Individual modules were
tested in isolation, and scalar and vector programs were run on
the full processor. The vector multiply-accumulate instruction was tested
using a 64-tap FIR filter on four lanes. The [testbench](tests/test_vmacc.py)
compares each lane's partial sums and the final results read back
from the scratchpad with values computed in Python.

The scratchpad was tested with 1, 2, 4, 8 and 16 lanes, both
in RTL and after synthesis with Yosys. All 109 tests passed across
46 simulation runs.

To run the full suite, put Icarus Verilog, Yosys and Vivado on
`PATH`. The [test runner](scripts/test_processor.py) uses Vivado's
simulation models for BRAMs and DSP slices. Run these commands
from the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tests/requirements.txt
make test
```

## Results
The full processor was synthesized for the Cora Z7-07S
(`xc7z007sclg400-1`) using Vivado 2025.1. Both configurations
used a 100 MHz clock constraint, 36-bit partial sums and the same
four-lane test program for comparison.

| Lanes | Slice LUTs | Flip-flops | RAMB18E1 | DSP48E1 | Worst setup slack |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 1,373 | 844 | 12 | 4 | +1.712 ns |
| 16 | 2,729 | 1,525 | 36 | 16 | +2.960 ns |

Quadrupling the number of lanes roughly doubled the processor's
LUT usage. Each additional lane used two 18 Kb BRAMs and one DSP
slice. These are out-of-context synthesis estimates before
placement and routing.

To reproduce the results, run the [synthesis targets](Makefile)
with Vivado on `PATH`.

```sh
make synth-vector-processor PYTHON=python3 LANES=4
make synth-vector-processor PYTHON=python3 LANES=16
```

## Future Work
The next step is to test the processor on more DSP algorithms.
Having worked on an 802.11 transceiver for the past year, I'm most
familiar with that protocol and will likely begin with packet
detection and equalization in the RX chain. These algorithms may
require specialized arithmetic units. For example, some packet
detection algorithms require division.

If the more computationally intensive algorithms work well, I plan
to try running the full 802.11 RX chain on the FPGA using multiple
cores. One of the biggest design decisions will be how to connect
the cores. AXI4-Stream interfaces lend themselves naturally to DSP
pipelines, but a shared memory bus may allow more efficient data
movement between processors.
