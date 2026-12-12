import random
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def replicated_reads_and_forwarding(d):
    regs = [None] * 32
    regs[0] = 0
    pending = None

    async def cycle(a, b, wen=0, rd=0, data=0, c=0):
        nonlocal pending
        before = [str(d.rs1_data.value), str(d.rs2_data.value), str(d.rs3_data.value)]
        d.clk.value = 0
        d.rs1.value, d.rs2.value, d.rs3.value = a, b, c
        d.wb_wen.value, d.wb_rd.value, d.wb_data.value = wen, rd, data
        await Timer(5, units="ns")
        assert [str(d.rs1_data.value), str(d.rs2_data.value), str(d.rs3_data.value)] == before
        if wen and rd:
            regs[rd] = data
        current = (regs[a], regs[b], regs[c])
        d.clk.value = 1
        await Timer(5, units="ns")
        if pending is not None:
            for signal, expected in zip((d.rs1_data, d.rs2_data, d.rs3_data), pending):
                if expected is not None:
                    assert int(signal.value) == expected
        pending = current

    # Initialize via the actual write port; all three read ports match every write.
    for r in range(32):
        await cycle(r, r, 1, r, (0x1020304 * r) & 0xffffffff, c=r)
    await cycle(0, 0, 1, 0, 0xffffffff)
    await cycle(3, 7, 1, 3, 0xdeadbeef)
    await cycle(7, 3, 1, 3, 0xcafebabe)
    await cycle(3, 3, 1, 3, 0x87654321)
    await cycle(3, 3)  # All copies retain the latest data.
    rng = random.Random(84)
    for _ in range(250):
        await cycle(rng.randrange(32), rng.randrange(32), rng.randrange(2),
                    rng.randrange(32), rng.getrandbits(32), c=rng.randrange(32))
    for r in range(32):
        await cycle(r, 31-r)
    await cycle(0, 0)
