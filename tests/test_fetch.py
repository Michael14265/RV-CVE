import os
from pathlib import Path
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def fetch_pipeline(d):
    words = [int(line, 16) for line in Path(os.environ["PROGRAM_FILE"]).read_text().splitlines()]
    pc = None
    pending = None

    async def cycle(reset=0, taken=0, target=0):
        nonlocal pc, pending
        d.clk.value = 0
        d.rst.value = reset
        d.branch_taken.value = taken
        d.branch_target.value = target
        expected = None if reset else pending
        pending = None if reset else pc
        pc = 0 if reset else (target if taken else (pc + 4) & 0xffffffff)
        await Timer(5, units="ns")
        d.clk.value = 1
        await Timer(5, units="ns")
        assert int(d.pc.value) == pc
        # Two I-mem registers: an address sampled at this edge is
        # visible after the next edge.
        assert int(d.valid.value) == (expected is not None)
        bad = expected is not None and (expected % 4 != 0 or expected >= len(words) * 4)
        assert int(d.fetch_fault.value) == bad
        if expected is not None:
            assert int(d.instruction_pc.value) == expected
        word = 0x13 if expected is None or bad else words[expected // 4]
        assert int(d.instruction.value) == word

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
    await cycle(taken=1, target=2044)  # Last ROM word.
    await cycle()  # Sequential overflow must not execute the aliased first word.
    await cycle(taken=1, target=2)
    await cycle(taken=1, target=0)
    for _ in range(4):
        await cycle()
