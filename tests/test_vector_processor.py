"""Execute the ROM with no testbench control of dispatch or scratchpad ownership."""
import json
import os
from pathlib import Path
import cocotb
from common import start, tick, vector_result


@cocotb.test()
async def vector_program(d):
    program = json.loads(Path(os.environ['PROGRAM_EXPECTED']).read_text())
    ops, inputs = program['operations'], program['inputs']
    mnemonics = ['vadd', 'vsub', 'vmul', 'vand', 'vor', 'vxor']
    assert set(ops) == {f'{op}.{mode}' for op in mnemonics for mode in ('vv', 'vx')}
    expected = [x & 0xffffffff for x in inputs]
    writes = []
    for i, name in enumerate(ops):
        op, mode = name.split('.')
        length = 4 if i == len(ops)-1 else 32
        a = expected[96:128] if i == 2 else inputs[:32]
        b = expected[64:96] if i == 1 else inputs[32:]
        if mode == 'vx':
            a = [program['scalar']] * length
        expected.extend(vector_result(mnemonics.index(op), a[j], b[j]) for j in range(length))
        writes.extend(range(16+8*i, 16+8*i+length//4))

    await start(d, 'global_ren global_wen global_rdaddr global_wraddr global_wdata')
    # Abort an in-flight multiply and restart with the pipeline partially filled.
    for _ in range(200):
        if int(d.vector_wen.value):
            break
        await tick(d)
    else:
        assert False, 'No vector writes before reset'
    await tick(d, rst=1)
    assert not int(d.vector_op_active.value)
    await tick(d, rst=0)

    scalar_writes, vector_writes = [], []
    for _ in range(600):
        if int(d.halted.value):
            break
        if int(d.wb_wen.value):
            rd, data = int(d.wb_rd.value), int(d.wb_data.value)
            scalar_writes.append((rd, data))
            if rd == 20:
                assert int(d.vector_op_active.value), 'Independent scalar work must overlap dispatch'
        if int(d.vector_wen.value):
            vector_writes.append(int(d.vector_wraddr.value))
        if int(d.vector_op_active.value):
            assert not int(d.scalar_ren.value) and not int(d.scalar_wen.value)
        await tick(d)
    else:
        assert False, 'Program did not halt'
    assert not int(d.fault.value)
    assert int(d.fault_pc.value) == program['labels']['stop']
    assert vector_writes == writes
    expected_wb = [(i % 8 + 1, x & 0xffffffff) for i, x in enumerate(inputs)]
    expected_wb += [(1, 0), (2, 128), (3, program['scalar'] & 0xffffffff)]
    expected_wb += [(4+i, 256+128*i) for i in range(len(ops))]
    expected_wb += [(20, i+1) for i in range(len(ops))]
    expected_wb.append((21, expected[-1]))
    assert scalar_writes == expected_wb, (scalar_writes, expected_wb)
    for i, word in enumerate(expected):
        await tick(d, global_ren=1, global_rdaddr=4*i)
        assert int(d.global_rvalid.value) and not int(d.vector_op_active.value)
        assert int(d.global_rdata.value) == word, (i, hex(word), d.global_rdata.value)
    d._log.info('Verified %d words, %d vector row writes and %d scalar writes',
                len(expected), len(writes), len(scalar_writes))
