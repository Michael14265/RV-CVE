import random
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def formats_and_boundaries(d):
    rng = random.Random(32)
    for fmt, bits, alignment in [(1, 12, 1), (2, 12, 1), (3, 13, 2), (4, 32, 4096), (5, 21, 2)]:
        low = -(1 << (bits - 1))
        high = (1 << (bits - 1)) - alignment
        values = [low, low + alignment, -alignment, 0, alignment, high]
        values += [rng.randrange(low // alignment, high // alignment + 1) * alignment for _ in range(100)]
        for value in values:
            u = value & ((1 << bits) - 1)
            # Encode a chosen numeric immediate, then require exact recovery.
            # Random unrelated instruction bits ensure they cannot leak into the result.
            insn = rng.getrandbits(32)
            if fmt == 1:
                insn = (insn & 0x000fffff) | (u << 20)
            elif fmt == 2:
                insn = (insn & 0x01fff07f) | ((u >> 5) << 25) | ((u & 31) << 7)
            elif fmt == 3:
                insn = (insn & 0x01fff07f) | (((u >> 12) & 1) << 31) | (((u >> 11) & 1) << 7) | (((u >> 5) & 63) << 25) | (((u >> 1) & 15) << 8)
            elif fmt == 4:
                insn = (insn & 0xfff) | u
            else:
                insn = (insn & 0xfff) | (((u >> 20) & 1) << 31) | (((u >> 1) & 1023) << 21) | (((u >> 11) & 1) << 20) | (((u >> 12) & 255) << 12)
            d.instruction.value = insn
            d.imm_format.value = fmt
            await Timer(1, units="ns")
            assert int(d.immediate.value) == value & 0xffffffff, (fmt, value, hex(insn))
    for fmt in (0, 6, 7):
        d.instruction.value = 0xffffffff
        d.imm_format.value = fmt
        await Timer(1, units="ns")
        assert int(d.immediate.value) == 0
