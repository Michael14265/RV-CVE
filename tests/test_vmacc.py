"""Follow signed FIR data from scalar stores through DSP P, the tree and BRAM."""
import csv
import json
import os
from pathlib import Path

import cocotb
from common import start, tick, vector_result


@cocotb.test()
async def fir64(d):
    fixture = json.loads(Path(os.environ['PROGRAM_EXPECTED']).read_text())
    samples, taps = fixture['samples'], fixture['taps']
    windows = [samples[4:], samples[:64], [fixture['scalar']]*64, samples[:4]]
    memory = d.data_memory
    await start(d, 'global_ren global_wen global_rdaddr global_wraddr global_wdata')

    # Interrupt both a live accumulator and a partly filled reduction tree.
    for abort_edge in (9, 21):
        for _ in range(450):
            if int(d.vector_op_active.value) and int(d.vector_alu_op.value) == 6:
                break
            await tick(d)
        else:
            assert False, 'No VMACC issued'
        for _ in range(abort_edge):
            await tick(d)
        await tick(d, rst=1)
        assert not int(d.vector_op_active.value) and not int(memory.reduced_valid.value)
        await tick(d, rst=0)

    records, loads = [], []
    edge = 0
    for _ in range(600):
        if int(d.halted.value):
            break
        if int(d.wb_wen.value) and int(d.wb_rd.value) >= 20:
            loads.append((int(d.wb_rd.value), int(d.wb_data.value)))
        if int(d.vector_op_active.value) and int(d.vector_alu_op.value) == 6:
            index = len(records)
            window = windows[index]
            rows = len(window)//4
            products = [x*h for x, h in zip(window, taps)]
            last = rows + 6
            assert int(d.vector_ren.value) == (edge < rows)
            assert int(d.accumulate.value) == (5 <= edge < rows+4)
            assert int(d.reduce_enable.value) == (edge == rows+4)
            assert int(d.vector_wen.value) == int(memory.reduced_valid.value) == (edge == last)
            if edge >= 5:
                # Sample before this edge, starting with the E4 product in P.
                n = min(edge-4, rows)
                partials = [memory.banks[b].unit.result.value.signed_integer for b in range(4)]
                assert partials == [sum(products[b:4*n:4]) for b in range(4)], (index, edge, partials)
            if edge == last:
                dest = 16*int(d.vector_wraddr.value) + 4*int(d.vector_wrbank.value)
                assert dest == 532 + index*4
                total = memory.reduction.full_sum.value.signed_integer
                assert total == sum(products)
                value = int(memory.reduced.value)
                assert value == (total >> 6) & 0xffffffff
                records.append([dest, len(window), *partials, total, total >> 6, value])
                edge = 0
            else:
                edge += 1
        else:
            assert edge == 0, 'Busy dropped before final write'
        await tick(d)
    assert int(d.halted.value) and not int(d.fault.value)
    assert int(d.fault_pc.value) == fixture['labels']['stop']
    assert len(records) == 4
    assert loads == [(20+i, row[-1]) for i, row in enumerate(records)]

    # Check both ordinary vector instructions, untouched words and all inputs.
    expected = samples + taps + fixture['guards']
    expected[133:137] = [row[-1] for row in records]
    for op in (2, 0):
        expected.extend(vector_result(op, samples[i], taps[i]) for i in range(4))
    for i, word in enumerate(expected):
        await tick(d, global_ren=1, global_rdaddr=4*i)
        assert int(d.global_rvalid.value)
        observed = int(d.global_rdata.value)
        assert observed == word & 0xffffffff, (4*i, word, observed)
        if 133 <= i <= 136:
            records[i-133].append(d.global_rdata.value.signed_integer)

    with open('fir_readback.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['address', 'VL', 'P0', 'P1', 'P2', 'P3', 'sum38', 'expected',
                         'tree_u32', 'readback_signed'])
        writer.writerows(records)
    d._log.info('FIR reductions verified: %s', records)
