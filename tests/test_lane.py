import random
import cocotb
from common import start, tick, product


@cocotb.test()
async def multiply_pipeline_and_explicit_writeback(d):
    await start(d, "ren rdaddr_a rdaddr_b wraddr wen wdata write_dsp opcode")
    rng = random.Random(1209)
    pairs = [(0, 0), (1, 0xffff), (0xffff, 0xffff), (0x8000, 0x7fff),
             (0x8000, 0x8000), (0x7fff, 0x7fff)]
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(12)]
    for i, (a, b) in enumerate(pairs):
        await tick(d, ren=0, wen=1, write_dsp=0, wraddr=2*i, wdata=a, opcode=0)
        await tick(d, wraddr=2*i+1, wdata=b)
    # Isolated operation, exact four-advance DSP latency, and frozen output.
    await tick(d, rst=1, wen=0)
    await tick(d, rst=0, ren=1, rdaddr_a=8, rdaddr_b=9)  # E0
    for _ in range(3):
        await tick(d, ren=0, opcode=1)
        assert int(d.result.value) == 0
    await tick(d)  # E4
    expected = product(*pairs[4])
    assert int(d.result.value) == expected
    await tick(d, opcode=0, wen=1, write_dsp=1, wraddr=511)  # E5
    await tick(d, wen=0, ren=1, rdaddr_a=511, rdaddr_b=511)
    assert int(d.rdata_a.value) == int(d.rdata_b.value) == expected
    assert int(d.result.value) == expected

    # One new pair per cycle; stall midway to verify all DSP stages hold.
    await tick(d, rst=1, ren=0)
    await tick(d, rst=0, ren=1, rdaddr_a=0, rdaddr_b=1, opcode=0)
    for advance in range(len(pairs) + 3):
        next_pair = min(advance + 1, len(pairs) - 1)
        await tick(d, opcode=1, rdaddr_a=2*next_pair, rdaddr_b=2*next_pair+1)
        if advance >= 3:
            assert int(d.result.value) == product(*pairs[advance - 3])
        if advance == 7:
            held = int(d.result.value)
            await tick(d, opcode=0)
            await tick(d)
            assert int(d.result.value) == held
    # Reset clears the DSP even when opcode is NOP.
    await tick(d, opcode=0, rst=1, ren=0)
    assert int(d.result.value) == 0
