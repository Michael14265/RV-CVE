"""128 independent products per lane, with overlapping BRAM reads/writeback."""
import csv
import json
import os
from pathlib import Path
import random

import cocotb
from cocotb.utils import get_sim_time
from common import start, tick, byte_address


@cocotb.test()
async def vector_mul_128(d):
    lanes = int(os.environ.get("LANECOUNT", "4"))
    length = 128
    seed = 0x12816
    rng = random.Random(seed)
    resources = json.loads(Path(os.environ["RESOURCE_REPORT"]).read_text())
    assert resources["lanes"] == lanes
    assert resources["DSP48E1"] == lanes and resources["RAMB18E1"] == 2 * lanes
    inputs = []
    expected = []
    hex_dir = Path("inputs")
    hex_dir.mkdir(exist_ok=True)
    directed = [(0, -32768), (1, -1), (-1, -1), (-32768, -32768),
                (32767, 32767), (-32768, 32767), (17, -29)]
    for bank in range(lanes):
        pairs = [(rng.randint(-32768, 32767), rng.randint(-32768, 32767))
                 for _ in range(length)]
        # Stagger corner cases so lanes do not share identical input vectors.
        for index, pair in enumerate(directed):
            pairs[(index + bank * 7) % length] = pair
        a, b = zip(*pairs)
        words = [x & 0xffff for x in a + b]
        path = hex_dir / f"lane_{bank:02d}.hex"
        path.write_text("".join(f"{word:08x}\n" for word in words))
        inputs.append([int(line, 16) for line in path.read_text().splitlines()])
        # Reference uses the original Python signed integers, not DUT helpers.
        expected.append([(x * y) & 0xffffffff for x, y in pairs])

    await start(d, "scalar_ren scalar_wen scalar_rdaddr scalar_wraddr scalar_wdata global_ren global_wen global_rdaddr global_wraddr global_wdata access_owner vector_ren vector_wen vector_rdaddr_a vector_rdaddr_b vector_wraddr dsp_enable scalar_a use_scalar_a vector_alu_op accumulate reduce_enable vector_wrbank")
    d.vector_alu_op.value = 2
    load_cycles = 0
    for bank, words in enumerate(inputs):
        assert len(words) == 256 and all(0 <= word <= 0xffff for word in words)
        for offset, word in enumerate(words):
            await tick(d, scalar_wen=1, scalar_wraddr=byte_address(bank, offset, lanes), scalar_wdata=word)
            load_cycles += 1

    compute_cycles = 0
    writes = []
    reads = []
    # E0..E132 inclusive. BRAM read at E(k), DSP output after E(k+4),
    # writeback consumes that output on E(k+5).
    for edge in range(length + 5):
        read = edge < length
        write = 5 <= edge < length + 5
        await tick(d, scalar_wen=0, scalar_ren=0, access_owner=2,
                   vector_ren=int(read), vector_wen=int(write),
                   vector_rdaddr_a=edge if read else 0,
                   vector_rdaddr_b=128+edge if read else 0,
                   vector_wraddr=256+edge-5 if write else 0,
                   dsp_enable=int(1 <= edge <= length+3))
        compute_cycles += 1
        if int(d.vector_ren.value):
            reads.append((edge, int(d.vector_rdaddr_a.value), int(d.vector_rdaddr_b.value)))
        if int(d.vector_wen.value):
            writes.append((edge, int(d.vector_wraddr.value)))
    assert compute_cycles == 133
    assert reads == [(k, k, 128+k) for k in range(length)]
    assert writes == [(k+5, 256+k) for k in range(length)]

    # First readback request also exits vector mode; no idle cycle is needed.
    readback_cycles = 0
    readback_rows = []
    for bank in range(lanes):
        for k, want in enumerate(expected[bank]):
            await tick(d, access_owner=0, vector_wen=0, vector_ren=0, dsp_enable=0,
                       scalar_ren=1, scalar_rdaddr=byte_address(bank, 256+k, lanes))
            got = int(d.scalar_rdata.value)
            assert got == want, f"lane {bank}, product {k}: {got:08x} != {want:08x}"
            readback_rows.append({
                "lane": bank, "element": k, "word_offset": 256+k,
                "scalar_byte_address": byte_address(bank, 256+k, lanes),
                "sample_time_ns": float(get_sim_time(units="ns")),
                "expected_hex": f"{want:08x}", "readback_hex": f"{got:08x}",
                "match": got == want,
            })
            readback_cycles += 1
    for bank, words in enumerate(inputs):
        for offset, want in enumerate(words):
            await tick(d, scalar_rdaddr=byte_address(bank, offset, lanes))
            assert int(d.scalar_rdata.value) == want, f"source changed: lane {bank}, word {offset}"

    with Path("readback.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(readback_rows[0]))
        writer.writeheader()
        writer.writerows(readback_rows)

    multiplies = lanes * length
    burst_rate = multiplies / compute_cycles
    report = {
        "simulation": os.environ["SIM_TARGET"], "seed": seed,
        "lanes": lanes, "vector_length": length, "multiplies": multiplies,
        "compute_cycles": compute_cycles, "first_read_edge": reads[0][0],
        "first_write_edge": writes[0][0], "last_write_edge": writes[-1][0],
        "writeback_cycles": len(writes),
        "verified_memory_products": len(readback_rows), "readback_file": "readback.csv",
        "scalar_load_cycles": load_cycles, "scalar_result_readback_cycles": readback_cycles,
        "source_integrity_check_cycles": lanes * 256,
        "load_compute_readback_cycles": load_cycles + compute_cycles + readback_cycles,
        "sustained_multiplies_per_cycle": lanes,
        "burst_multiplies_per_cycle": burst_rate,
        "sustained_multiplies_per_cycle_per_DSP": lanes / resources["DSP48E1"],
        "burst_multiplies_per_cycle_per_DSP": burst_rate / resources["DSP48E1"],
        "sustained_multiplies_per_cycle_per_LUT": lanes / resources["LUT"],
        "burst_multiplies_per_cycle_per_LUT": burst_rate / resources["LUT"],
        "resources": resources,
        "timing_note": "Functional simulation only; no achieved MHz claim. Reset/startup and verification-only source reads excluded from workload cycles.",
    }
    Path("density.json").write_text(json.dumps(report, indent=2) + "\n")
    summary = (
        f"{lanes} lanes x {length} elements: {multiplies} correct signed multiplies\n"
        f"Compute: {compute_cycles} cycles; writes E{writes[0][0]}..E{writes[-1][0]}\n"
        f"Throughput: {lanes} multiplies/cycle sustained; {burst_rate:.6f} including fill/drain\n"
        f"Per DSP: {report['sustained_multiplies_per_cycle_per_DSP']:.6f} sustained, "
        f"{report['burst_multiplies_per_cycle_per_DSP']:.6f} whole burst\n"
        f"Per LUT: {report['sustained_multiplies_per_cycle_per_LUT']:.6f} sustained, "
        f"{report['burst_multiplies_per_cycle_per_LUT']:.6f} whole burst\n"
        f"Scalar loading: {load_cycles} cycles; result readback: {readback_cycles} cycles\n"
        f"Resources: {resources['LUT']} LUTs, {resources['FF']} fabric FFs, "
        f"{resources['RAMB18E1']} RAMB18E1s, {resources['DSP48E1']} DSP48E1s\n"
        f"{report['timing_note']}\n"
    )
    Path("density.txt").write_text(summary)
    d._log.info("\n%s", summary)
