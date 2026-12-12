# Interleaved vector scratchpad

The default scratchpad has **four lanes, four DSPs, and 8 KiB of usable
memory**. Each lane owns 512 32-bit words. Two physical copies of each bank
provide two independent FU reads and one shared write, using eight RAMB18E1
blocks in total. Every write updates both copies.

## Addressing and lane ownership

Scalar and global ports use aligned **local byte addresses**. The scratchpad
does not decode system bus addresses. With four lanes, each external address
is 13 bits: bits `[1:0]` must be zero, `[3:2]` select the bank, and `[12:4]`
select the row within that bank.

| Byte address | Word address | Bank / DSP | Row |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 0 |
| 4 | 1 | 1 | 0 |
| 8 | 2 | 2 | 0 |
| 12 | 3 | 3 | 0 |
| 16 | 4 | 0 | 1 |
| 20 | 5 | 1 | 1 |
| 8188 | 2047 | 3 | 511 |

For any supported lane count:

```
word = byte_address >> 2
bank = word % LANECOUNT
row = word >> clog2(LANECOUNT)
byte_address = 4 * (row * LANECOUNT + bank)
```

`LANECOUNT` defaults to 4 and must be a positive power of two. `ADDR_WIDTH`
must equal `11 + clog2(LANECOUNT)`. One-lane operation is supported.

Each DSP can read and write **only its own bank**. At four lanes, DSP k owns
word addresses whose remainder modulo 4 is k. FU addresses are 9-bit row
indices, broadcast to all lanes; each lane operates on its own data at those
rows. No cross-lane routing is provided.

## Ports and ownership

`vector_scratchpad` in `rtl/vector_mem.sv` has one clock and synchronous reset.
The controller sets `access_owner[1:0]`:

| Value | Owner | Enabled activity |
| ---: | --- | --- |
| 0 | Scalar core | Scalar memory port |
| 1 | Global/shared-bus adapter | Global memory port |
| 2 | Attached FUs | Broadcast reads, DSP advances, lane-local writeback |
| 3 | Idle | No memory access or DSP advance |

The scalar and global interfaces each expose the following signals, prefixed
with `scalar_` or `global_`:

| Signal | Meaning |
| --- | --- |
| `ren`, `wen` | Read/write enables sampled at the rising edge |
| `rdaddr`, `wraddr` | Separate local byte addresses, `ADDR_WIDTH` bits |
| `wdata` | 32-bit write data |
| `rdata` | 32-bit read result |
| `rvalid` | Read result is valid for this client |

Only the selected owner's requests take effect. Other clients' controls,
including FU enables and opcode, are ignored. There are no queues, grants,
or ready signals: every enabled selected access is accepted unless reset
is asserted. Ownership may change every cycle.

A read becomes valid just after the edge accepting it. Bank selection and
response ownership are registered, so changing `access_owner` between edges
does not reroute that response. Both data outputs share the returned data;
only the client with `rvalid=1` should consume it. Data need not hold when
valid is low. Each valid flag describes the most recent edge, so it stays
high across consecutive reads for the same client.

The selected owner may read and write in the same cycle at different
locations. Same-bank/same-row read/write collisions are outside the contract
and rejected in RTL simulation. External reads use the same row on both
replicas, so inactive FU address inputs cannot create false collisions.
Full-word accesses only: byte enables and a concrete shared-bus protocol
belong in a future adapter.

Reset suppresses writes and reads, clears response-valid flags and the DSP
pipelines, and preserves memory contents. Idle preserves memory and DSP
state and clears response-valid flags at the next edge.

This replaces the former `vector_mode` and unprefixed scalar interface.
The old bank-major layout (`bank * 2048 + row * 4`) is no longer valid.
Software loaders and readback tools must use the interleaved address formula.

## FU operation and scheduling

The processor supplies the following controls internally. Standalone
scratchpad tests drive them directly.

| Signal | Behavior |
| --- | --- |
| `vector_ren`, `vector_rdaddr_a`, `vector_rdaddr_b` | Read both replicas at the given 9-bit rows in all banks |
| `vector_wen`, `vector_wraddr` | Write each lane's 32-bit result at the given row |
| `use_scalar_a`, `scalar_a` | Broadcast a 16-bit operand instead of reading operand A from the first replica |
| `vector_alu_op` | Low three bits of the validated [ISA operation](README.md) |
| `dsp_enable` | Advance the operand and result registers when the FUs own the scratchpad |

Each lane holds one DSP48E1 in dynamic mode. The multiplier uses its A and B
inputs. For other operations the right operand occupies the concatenated A/B
input and the left operand goes through C. One fabric register plus the DSP C
register aligns the left operand with the two A/B registers. The DSP computes
C minus A/B for subtraction. Logic operations keep the low 16 bits and clear
the high half of the word.

Keep the operation and scalar selection stable until the final write.
In `.vx`, dispatch mirrors B's address on both read ports because the two
BRAMs share an enable. A single row follows this schedule.

| Edge | Multiply | Add, subtract, logic |
| --- | --- | --- |
| E0 | Read operands | Read operands |
| E1–E3 | Advance DSP | Advance DSP |
| E4 | Advance DSP | Store P |
| E5 | Store P | Done |

Pipelined operations can overlap reads, DSP advances, and writes at distinct
rows. FU writes must not collide with either active read address. Switching
owners does not automatically drain or restart the pipeline. External reads
can change the BRAM operand outputs, so the controller must reload needed FU
operands before consuming them after external access. Already captured DSP
stages remain frozen until FU advances resume.

## Verification and resources

Run from the workspace root:

```sh
make test-rtl
make test-mapped test-density
```

The latter command synthesizes the lane and scratchpads at 1, 2, 4, 8, and
16 lanes, then checks mapped simulations and the default four-lane workload.
To run an individual RTL configuration:

```sh
.venv/bin/python scripts/sim.py scratchpad --lanes 4
```

Four scratchpad tests run at each of five lane counts in both RTL and mapped
simulation. They exercise all six operations in both formats. Coverage includes interleaving and boundary rows, both
external ports, shared-data readback, owner changes between and across edges,
read-valid routing, ignored requests, reset, noncolliding concurrent reads
and writes, DSP pipeline freezes, and lane-local writeback through both copies.
Simulation uses Icarus/cocotb and the actual AMD BRAM/DSP primitive models.

Yosys 0.33, `synth_xilinx -family xc7`, flattened without I/O pads:

| Lanes | LUT cells | Fabric flip-flops | RAMB18E1 | DSP48E1 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 167 | 18 | 2 | 1 |
| 2 | 339 | 35 | 4 | 2 |
| **4 (default)** | **360** | **68** | **8** | **4** |
| 8 | 692 | 133 | 16 | 8 |
| 16 | 1290 | 262 | 32 | 16 |

The flip-flop column excludes registers inside DSP/BRAM primitives. These are
mapped LUT-cell counts, not Vivado's physical LUT utilization after packing.
Reports are in `build/synth/scratchpad_<lanes>/resources.json`, with all
configurations collected in `build/synth/summary.json`.

The default workload verified **512 products in 133 compute cycles** in both
RTL and mapped simulation: 128 products per lane, writes on E5–E132. Sustained
throughput is four products per cycle; including pipeline fill/drain, it is
3.849624 products per cycle. Loading takes 1024 scalar cycles and result
readback takes 512. Detailed results are under `build/sim/density_4/` and
`build/sim/density-mapped_4/`, including `density.json` and `readback.csv`.
No achieved MHz is claimed; placement/routing and system timing are not part
of these synthesis and functional checks.
