import random
import cocotb
from cocotb.triggers import Timer

MASK = 0xffffffff


def signed(x):
    return x if x < 0x80000000 else x - (1 << 32)


def reference(op, a, b):
    return {
        0: lambda: a + b, 1: lambda: a - b,
        2: lambda: a << (b & 31),
        3: lambda: int(signed(a) < signed(b)),
        4: lambda: int(a < b), 5: lambda: a ^ b,
        6: lambda: a >> (b & 31),
        7: lambda: signed(a) >> (b & 31),
        8: lambda: a | b, 9: lambda: a & b, 10: lambda: b,
    }.get(op, lambda: 0)() & MASK


async def check(d, op, src1, src2, pc, immediate, select_a, select_b):
    for name, value in dict(branch_enable=0, branch_type=0, alu_op=op, src1=src1, src2=src2, pc=pc,
                            immediate=immediate, alu_src_a_pc=select_a,
                            alu_src_b_imm=select_b).items():
        getattr(d, name).value = value
    await Timer(1, units='ns')
    a = pc if select_a else src1
    b = immediate if select_b else src2
    expected = reference(op, a, b)
    assert int(d.result.value) == expected, (
        f'op={op} a={a:08x} b={b:08x} selects={select_a},{select_b} '
        f'expected={expected:08x} got={d.result.value}')


@cocotb.test()
async def operations_and_boundaries(d):
    values = [0, 1, 31, 32, 0x7fffffff, 0x80000000, 0xffffffff,
              0xaaaaaaaa, 0x55555555]
    for op in range(16):
        for a in values:
            for b in values:
                for sa, sb in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                    await check(d, op, a if not sa else a ^ MASK,
                                b if not sb else b ^ MASK,
                                a if sa else a ^ MASK,
                                b if sb else b ^ MASK, sa, sb)


@cocotb.test()
async def every_shift_amount(d):
    for op in [2, 6, 7]:
        for a in [1, 0x80000000, 0x87654321, MASK]:
            for shift in range(32):
                for upper in [0, 0x400, 0xffffffe0]:
                    for sb in [0, 1]:
                        await check(d, op, a, shift | upper, 0, shift | upper, 0, sb)


@cocotb.test()
async def deterministic_random(d):
    rng = random.Random(0x32a1)
    for _ in range(2000):
        await check(d, rng.randrange(16), *(rng.getrandbits(32) for _ in range(4)),
                    rng.randrange(2), rng.randrange(2))


@cocotb.test()
async def branch_comparisons_and_target(d):
    from branch_reference import taken
    values = [0, 1, 0x7fffffff, 0x80000000, 0xffffffff]
    # Include all zero/multi-bit invalid encodings, both enables, and sign edges.
    for kind in range(64):
        for enable in [0, 1]:
            for a in values:
                for b in values:
                    d.src1.value, d.src2.value = a, b
                    d.pc.value, d.immediate.value = 0x100, 0xfffffff0
                    d.alu_op.value = 0
                    d.alu_src_a_pc.value = d.alu_src_b_imm.value = 1
                    d.branch_enable.value, d.branch_type.value = enable, kind
                    await Timer(1, units='ns')
                    assert int(d.branch_taken.value) == taken(kind, a, b, enable), (kind, a, b)
                    assert int(d.result.value) == 0xf0
