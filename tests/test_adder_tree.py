import os
import random
import cocotb
from common import start, tick


@cocotb.test()
async def signed_reductions(d):
    lanes = int(os.environ['LANECOUNT'])
    width = int(os.environ['INPUT_WIDTH'])
    levels = lanes.bit_length() - 1
    shift = width + levels - 32
    mask = (1 << width) - 1
    lo, hi = -(1 << (width-1)), (1 << (width-1))-1
    rng = random.Random(309)
    await start(d, 'enable data_in')
    pending = [None] * max(0, levels-1)
    vectors = [[x]*lanes for x in (lo, hi, -1, 0, 1)]
    vectors += [[lo]*(lanes//2) + [hi]*(lanes-lanes//2), [-1]+[0]*(lanes-1)]
    vectors += [[rng.randint(lo, hi) for _ in range(lanes)] for _ in range(200)]
    for i, values in enumerate(vectors + [[0]*lanes]*levels):
        enable = i < len(vectors) and (i < 10 or rng.random() < 0.7)
        reset = i in (5, 72, 135)
        packed = sum((v & mask) << (j*width) for j, v in enumerate(values))
        await tick(d, rst=int(reset), enable=int(enable), data_in=packed)
        if reset:
            pending = [None] * len(pending)
        pending.append(sum(values) if enable and not reset else None)
        total = pending.pop(0)
        assert int(d.result_valid.value) == (total is not None), i
        if total is not None:
            assert d.full_sum.value.signed_integer == total, (i, values)
            assert d.result.value.signed_integer == total >> shift, (i, total)
