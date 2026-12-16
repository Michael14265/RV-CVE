# RV-CVE: An FPGA-Optimized RISC-V Processor with a Custom Vector Engine

## Overview
This repo contains RTL design for a RISC-V processor optimized
for FPGA systems, that contains a custom vector execution engine
and instructions, for efficient exploitation of DLP using the
native resources of an FGPA.

## Project Motivation
The personal motivation for this project stems from initial work
done on attempting to re-create the eGPU, designed and presented
by Martin Langhammar in a series of papers, and implement an 802.11
RX chain using a series of these cores in parallel. The essential
motivation for the eGPU (that I could grasp) is an efficiently
designed, DLP focused processor for FPGA systems, that is able
to sustain very high clock frequencies and using as few of the 
on-board resources as possible. This efficient would hypothetically
enable packing of large numbers of these cores onto a single FPGA,
enhancing the computational capability. 

While attempting to implement various 802.11 RX focused kernels on
a re-creation of the eGPU, I found a substantial portion of the
programs were running sequential operations, making poor usage of
the GPU style processor resources. In addition, at the same time I
was reading into vector architectures and the ability of the RISC-V
ISA to implement custom instructions for DSAs.

This led me to an alternative architecture that I wanted to 
investigate in this project, meeting the following requirements.
This processor would have the following features.

1. Implement this processor using an extension of the RISC-V ISA.
One of the hurdles to adoption of DSA that I've seen (in my 
admittedly limited experience) is that they introduce new 
programming and architectural paradigms that must be learned by
anyone seeking to use these DSAs. This is a necessary evil to a
certain extent, as significant performance improvements require
inventiveness and creative approaches to long standing problems,
but the more a DSA builds off an established and known paradigm,
the easier it will be to use by a greater number of people. This led
me to seek to implement this architecture off of RISC-V, as the use
of an established ISA as the basis would be more intuitive for the
general run of people than a entirely custom ISA, and it would
provide a greater number of premade compiler tools for later 
development.

2. Utilize vector based execution for exploitation of DLP.
One of the core problems I had initially using the GPU programming
paradigm for many of the 802.11 RX algorithms was large segments
of purely sequential operations. Vector processing seemed an 
interesting solution to this, as vector processors typically tie sequential datapaths alongside the vector execution engine, so it
seemed to potentially enable more efficient execution of scalar
operations. 

3. Combine the processor memory unit with the idea of a vector scratchpad.
This is the most architecturally unique feature this project implements, although it has been implemented previously in architectures like the VectorBlox MXP, which implements a vector
processor on FPGA using a vector scratchpad and multiple lanes. The key idea here is that with these types of application specific
programs, the key challenge is meeting the high throughput 
requirements of DSP algorithms. For example, a typical 802.11 RX
chain might have a sample rate of 20 MSPS, and so must be able to 
process a sample at that incoming rate. The typical design of a
vector processor, with a separate set of vector registers, would
incur a substantial overhead due to the necessity of vector load 
and store operations surround a vector arithmetic instruction. 
This is usually amortized by the length of general purpose programs
that vector processors usually implement / are optimized for, but
for a small, appplication specific program, a vector execution unit
that reads directly from memory is worth investigating for it's 
elimination of the need for these setup instructions. 

4. Minimize LUT usage.
This goal stems largely from what I've derived of Langhammar's work,
where a large emphasis is placed on minimizing area usage of soft
processor systems in order to enable more of the processors to be
implemented in a single FPGA system. In particular, FPGA systems
tend to be LUT constrained rather than BRAM or DSP slice 
constrained, so this processor focused on minimizing LUT usage, and
maximizing utilization of hard resources like BRAM and DSP slices.

In addition, I noticed that the lane structure I ended up using,
i.e the direct connection of a 2R1W port memory unit, implemented
using BRAM, and a DSP slice, made for a very efficient structure
for computation, as it allows for fully pipelined operand reads,
computation, and writeback without the inherent need for LUTs. 
(Obviously for real systems a degree of multiplexing is required,
introducing LUTs.)

## Micro-architecture
This processor was implemented off of a recent paper written by 
Martin Langhammar, "Minimum RISC-V: Maximum FPGA Efficiency".
In this paper, he introduces an efficient scalar RISC-V processor
implementation for FPGA. It deviates slightly from the standard
5 stage pipeline, introudcing a total of 8 stages, as one of his
goals was to sustain high clock frequencies, and the abundance
of registers within FPGA systems meant that there was not a 
significant additional cost to doing so. 

![Processor pipeline showing the scalar datapath, vector dispatch unit and shared scratchpad](docs/processor.png)

The major changes made to the initial scalar core lie primarily
in the inclusion of a vector dispatch unit, and the vector 
scratchpad and execution unit in place of standard D-mem. 
The vector dispath unit takes as input rs1-3 (3 ported register
memory is used in this design to allow for the selected vector
instructions) and the decoded instruction forwarded from the decode
stage. The dispath unit stores the vector length register, and on
receiving a valid vector instruction, will dispatch the necessary
control signals to the vector execution unit and scratchpad to 
perform the vector operation.

[![Four-lane vector scratchpad showing the connection between each memory bank and its DSP slice](docs/vector-scratchpad-overview.png)](docs/vector-scratchpad.png)

The above diagram showcases the structure of the vector memory and
execution unit. A lane refers to a replicated BRAM unit and it's
direct connection to a DSP slice. The memory unit is implemented
as interleaved banked memory, with the scalar core having access
to the full memory array, and each DSP slice only able to read and
write to it's specific bank. This means that all vector operations
must be aligned according to the number of lanes, and the output
vector must be accordingly aligned. This simplifed the design and
reduced the need for a crossbar or alignment network, which is
typically a large source of LUT usage (see Langhammer's paper
"Banked Memories for Soft SIMT Processors". In these processors,
the crossbards and hazard handling tended to represent the lion's
share of the LUT usage as the number of banks increased).

On the RHS of the diagram, you can also see the design of the adder 
tree for implementation of the VMACC instruction, essential for
implementation of DSP filter operations. The needed structure is 
relatively simple, as DSP slices support MACC operations natively,
so the final adder tree is only required for a final reduction 
between the partial sum calculated by each lane. 

## Testing
Testing was done with cocotb and Icarus Verilog, covering individual
modules and scalar and vector programs running on the full processor.
The vector multiply-accumulate instruction was tested using a 64-tap
FIR filter on four lanes. The [testbench](tests/test_vmacc.py) compares
each lane's partial sums and the final results read back from the
scratchpad with values computed in Python.

The scratchpad was tested with 1, 2, 4, 8 and 16 lanes, both
in RTL and after synthesis with Yosys. All 109 tests passed across
46 simulation runs. See [scripts.md](scripts.md#run-simulations)
for instructions on running `make test`.

## Results
The full processor was [synthesized](scripts.md#synthesize-the-vector-processor)
for the Cora Z7-07S (`xc7z007sclg400-1`) using Vivado 2025.1.
Both configurations used a 100 MHz clock constraint, 36-bit partial
sums and the same four-lane test program for comparison.

| Lanes | Slice LUTs | Flip-flops | RAMB18E1 | DSP48E1 | Worst setup slack |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 1,373 | 844 | 12 | 4 | +1.712 ns |
| 16 | 2,729 | 1,525 | 36 | 16 | +2.960 ns |

Quadrupling the number of lanes roughly doubled the LUT usage
of the processor, with each additional lane using two 18 Kb BRAMs
and one DSP slice. These are out-of-context synthesis estimates
before placement and routing.

These initial results are encouraging, as LUT usage is relatively
modest, the scaling with the number of lanes is minimal, and the
processor was able to run an FIR filter successfully.

## Future Work
The next step in development of this processor is to begin testing
it's ability to run useful DSP algorithms. Working on an 802.11 
transceiver for the last year, I'm most familiar with that protocol,
and will likely begin with some of the core IP blocks used in the RX
chain, particularly packet detection and equalization. They will
also introduce the need to integrate specialized arithmetic units, 
as certain packet detection algorithms may require division. 

If the development of some of the more complex / computation heavy
algorithms used in the 802.11 RX chain goes well, I then expect to 
attempt to try running the full 802.11 RX chain directly on FPGA
using these cores. One of the biggest design decisions at this point
will be the interconnect strategy used. AXIS connections lend
themselves naturally to DSP pipelines, but for a more multiprocessor
oriented architecture, a shared memory bus enable more efficient
data movement between processors. 
