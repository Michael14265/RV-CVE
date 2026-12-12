import random
import cocotb
from common import start, tick, product


@cocotb.test()
async def multiply_pipeline_and_explicit_writeback(d):
    await start(d, "ren rdaddr_a rdaddr_b wraddr wen wdata accumulate dsp_enable scalar_a use_scalar_a vector_alu_op")
    d.vector_alu_op.value = 2
    rng = random.Random(1209)
    pairs = [(0, 0), (1, 0xffff), (0xffff, 0xffff), (0x8000, 0x7fff),
             (0x8000, 0x8000), (0x7fff, 0x7fff)]
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(12)]
    for i, (a, b) in enumerate(pairs):
        await tick(d, ren=0, wen=1, wraddr=2*i, wdata=a, dsp_enable=0)
        await tick(d, wraddr=2*i+1, wdata=b)
    # Isolated operation, exact four-advance DSP latency, and frozen output.
    await tick(d, rst=1, wen=0)
    await tick(d, rst=0, ren=1, rdaddr_a=8, rdaddr_b=9)  # E0
    for _ in range(3):
        await tick(d, ren=0, dsp_enable=1)
        assert int(d.result.value) == 0
    await tick(d)  # E4
    expected = product(*pairs[4])
    assert int(d.result.value) == expected
    await tick(d, dsp_enable=0, wen=1, wdata=int(d.result.value) & 0xffffffff, wraddr=511)  # E5
    await tick(d, wen=0, ren=1, rdaddr_a=511, rdaddr_b=511)
    assert int(d.rdata_a.value) == int(d.rdata_b.value) == expected
    assert int(d.result.value) == expected

    # One new pair per cycle; stall midway to verify all DSP stages hold.
    await tick(d, rst=1, ren=0)
    await tick(d, rst=0, ren=1, rdaddr_a=0, rdaddr_b=1, dsp_enable=0)
    for advance in range(len(pairs) + 3):
        next_pair = min(advance + 1, len(pairs) - 1)
        await tick(d, dsp_enable=1, rdaddr_a=2*next_pair, rdaddr_b=2*next_pair+1)
        if advance >= 3:
            assert int(d.result.value) & 0xffffffff == product(*pairs[advance - 3])
        if advance == 7:
            held = int(d.result.value)
            await tick(d, dsp_enable=0)
            await tick(d)
            assert int(d.result.value) == held
    # Reset clears the DSP even when dsp_enable is NOP.
    await tick(d, dsp_enable=0, rst=1, ren=0)
    assert int(d.result.value) == 0


@cocotb.test()
async def native_operations(d):
    from common import vector_result
    await start(d, "ren rdaddr_a rdaddr_b wraddr wen wdata accumulate dsp_enable scalar_a use_scalar_a vector_alu_op")
    rng = random.Random(491)
    pairs = [(0x8000, 0x7fff), (0xffff, 0x8000), (0x7fff, 0x7fff), (0, 0xffff)]
    pairs.extend((rng.getrandbits(32), rng.getrandbits(32)) for _ in range(28))
    for i, (a, b) in enumerate(pairs):
        await tick(d, wen=1, wraddr=2*i, wdata=a)
        await tick(d, wraddr=2*i+1, wdata=b)
    for op in range(6):
        for vx in (0, 1):
            latency = 4 if op == 2 else 3
            for edge in range(len(pairs) + latency):
                await tick(d, wen=0, ren=int(edge < len(pairs)), dsp_enable=int(edge > 0),
                           rdaddr_a=2*edge, rdaddr_b=2*edge+1, vector_alu_op=op,
                           use_scalar_a=vx, scalar_a=0x8123)
                if edge >= latency:
                    a, b = pairs[edge-latency]
                    expected = vector_result(op, 0x8123 if vx else a, b)
                    assert int(d.result.value) & (0xffff if op >= 3 else 0xffffffff) == expected, (op, vx, edge, hex(expected), d.result.value)
