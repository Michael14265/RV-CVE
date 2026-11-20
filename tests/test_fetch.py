import os
from pathlib import Path
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def fetch_pipeline(d):
    words = [int(line, 16) for line in Path(os.environ["PROGRAM_FILE"]).read_text().splitlines()]
    pc = None
    pending = [None]

    async def cycle(reset=0, taken=0, target=0):
        nonlocal pc
        d.clk.value = 0
        d.rst.value = reset
        d.branch_taken.value = taken
        d.branch_target.value = target
        pending.append(None if pc is None else words[pc // 4])
        expected = pending.pop(0)
        pc = 0 if reset else (target if taken else (pc + 4) & 0xffffffff)
        await Timer(5, units="ns")
        d.clk.value = 1
        await Timer(5, units="ns")
        assert int(d.pc.value) == pc
        # Two I-mem registers: an address sampled at this edge is
        # visible after the next edge.
        if expected is not None:
            assert int(d.instruction.value) == expected

    await cycle(reset=1)
    for _ in range(6):
        await cycle()
    await cycle(taken=1, target=48)  # Forward redirect, old fetches drain.
    for _ in range(4):
        await cycle()
    await cycle(taken=1, target=4)   # Backward redirect.
    await cycle(taken=1, target=28)  # Consecutive redirects.
    await cycle(taken=1, target=8)
    for _ in range(5):
        await cycle()
    await cycle(reset=1, taken=1, target=48)  # Reset wins over branch.
    for _ in range(8):
        await cycle()
    await cycle(taken=1, target=2044)  # Last ROM word, then redirect back.
    await cycle(taken=1, target=0)
    for _ in range(4):
        await cycle()
