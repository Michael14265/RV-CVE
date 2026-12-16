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


# Short ROM prefixes let us exercise schedule boundaries without changing the
# checked-in demo. Only the instruction ROM is initialized by the testbench.
NOP = 0x00000013
EBREAK = 0x00100073
VL4 = 0x0002200b
VL8 = 0x0004200b
ADD_ROW = 0x0000008b  # vadd.vv x1, x0, x0


async def boot(d, words):
    await start(d, 'global_ren global_wen global_rdaddr global_wraddr global_wdata')
    for i, word in enumerate(words):
        d.fetch_stage.memory.rom[i].value = word
    await tick(d, rst=1)
    await tick(d, rst=0)


@cocotb.test()
async def stop_blocks_younger_vector(d):
    for stop in (EBREAK, 0x00202083):  # lw x1, 2(x0) faults only in E2
        for younger in (VL8, ADD_ROW):
            await boot(d, [VL4, stop, younger, VL8])
            for _ in range(15):
                await tick(d)
                assert not int(d.vector_op_active.value)
                if int(d.halted.value):
                    assert int(d.dispatch.vl.value) == 4
            assert int(d.halted.value) and int(d.fault_pc.value) == 4
            assert int(d.fault.value) == (stop != EBREAK)


@cocotb.test()
async def parallel_issue_and_memory_boundaries(d):
    setup = [
        VL4,         # First command sees an empty older E2 slot.
        0x01000093,  # addi x1, x0, 16
        0x00700113,  # addi x2, x0, 7
        0x02000193,  # addi x3, x0, 32
        0x00002823,  # sw x0, 16(x0)  -- destination sentinel
        0x00002223,  # sw x0, 4(x0)
        0x00002423,  # sw x0, 8(x0)
        0x00002623,  # sw x0, 12(x0)
        0x00202023,  # sw x2, 0(x0)   -- completes on first ADD issue
    ]
    # A one-row ADD owns five edges. A command on the final write is
    # discarded. The very next vector command must see the newly stored data.
    words = setup + [ADD_ROW] + [NOP]*4 + [
        VL8, 0x0010818b,  # vadd.vv x3, x1, x1
    ] + [NOP]*4 + [0x02002203, EBREAK]  # lw x4, 32(x0) on the first free edge

    for abort in (True, False):
        await boot(d, words)
        for _ in range(24):
            if int(d.d_valid.value) and int(d.d_pc.value) == 4*len(setup):
                break
            await tick(d)
        else:
            assert False, 'ADD never reached D2'
        await tick(d)  # E1 of ADD, E2 of store
        assert int(d.scalar_wen.value) and not int(d.vector_op_active.value)
        assert int(d.e_result.value) == 0 and int(d.e_rs2.value) == 7
        for row in (1, 2):
            await tick(d)  # E2 of ADD, first request now registered
            assert int(d.e_pc.value) == 4*(len(setup) + 6*(row-1))
            assert int(d.dispatch.vl.value) == 4
            for edge in range(5):
                assert int(d.vector_op_active.value) and int(d.owner.value) == 2
                assert int(d.vector_ren.value) == (edge == 0)
                assert int(d.vector_wen.value) == (edge == 4)
                assert int(d.vector_wraddr.value) == row
                if abort and edge == 4:
                    break
                await tick(d)
            if abort:
                await tick(d, rst=1)
                await tick(d, rst=0, global_ren=1, global_rdaddr=16)
                assert int(d.global_rvalid.value) and int(d.global_rdata.value) == 0
                break
            assert not int(d.vector_op_active.value)
        if not abort:
            assert int(d.scalar_ren.value) and int(d.owner.value) == 0
            await tick(d)
            assert int(d.wb_wen.value) and int(d.wb_rd.value) == 4
            assert int(d.wb_data.value) == 28
            await tick(d)
            assert int(d.halted.value) and not int(d.fault.value)
