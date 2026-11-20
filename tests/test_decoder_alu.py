import cocotb
from cocotb.triggers import Timer


async def check(d, name, instruction, a, b, pc, expected,
                wb=0, branch=0, jump=0, jalr=0):
    d.clk.value = 0
    d.instruction.value = instruction
    d.src1.value = a
    d.src2.value = b
    d.pc.value = pc
    await Timer(1, units='ns')
    d.clk.value = 1
    await Timer(1, units='ns')
    assert int(d.result.value) == expected, (name, hex(expected), str(d.result.value))
    for signal, value in dict(illegal=0, writeback_sel=wb, branch=branch,
                              jump=jump, jalr=jalr).items():
        assert int(getattr(d, signal).value) == value, (name, signal)


@cocotb.test()
async def instruction_results(d):
    # Independent instruction/result examples catch operation-code mismatches.
    for name, f3, f7, a, b, expected in [
        ('ADD', 0, 0, 0xffffffff, 2, 1),
        ('SUB', 0, 32, 0, 1, 0xffffffff),
        ('SLL', 1, 0, 1, 31, 0x80000000),
        ('SLT', 2, 0, 0x80000000, 1, 1),
        ('SLTU', 3, 0, 0x80000000, 1, 0),
        ('XOR', 4, 0, 0xa5, 0x5a, 0xff),
        ('SRL', 5, 0, 0x80000000, 31, 1),
        ('SRA', 5, 32, 0x80000000, 31, 0xffffffff),
        ('OR', 6, 0, 0x81, 0x18, 0x99),
        ('AND', 7, 0, 0xa5, 0x3c, 0x24),
    ]:
        await check(d, name, 0x33 | f3 << 12 | f7 << 25, a, b, 0x100, expected)

    for name, f3, imm, a, expected in [
        ('ADDI', 0, 0xfff, 0, 0xffffffff),
        ('SLTI', 2, 0xfff, 0x80000000, 1),
        ('SLTIU', 3, 0xfff, 0x80000000, 1),
        ('XORI', 4, 0xfff, 0x80000000, 0x7fffffff),
        ('ORI', 6, 0x123, 0x80000000, 0x80000123),
        ('ANDI', 7, 0x123, 0xffffffff, 0x123),
        ('SLLI', 1, 31, 1, 0x80000000),
        ('SRLI', 5, 31, 0x80000000, 1),
        ('SRAI', 5, 0x41f, 0x80000000, 0xffffffff),
    ]:
        await check(d, name, 0x13 | f3 << 12 | imm << 20, a, 0xdeadbeef, 0x100, expected)

    await check(d, 'LUI', 0xabcde037, 0x1234, 0x5678, 0x100, 0xabcde000)
    await check(d, 'AUIPC', 0xabcde017, 0x1234, 0x5678, 0x100, 0xabcde100)
    for f3 in [2]:
        await check(d, 'load', 0xff000003 | f3 << 12, 0x100, 0x777, 0x800, 0xf0, wb=1)
    for f3 in [2]:
        await check(d, 'store', 0xfe000823 | f3 << 12, 0x100, 0x777, 0x800, 0xf0)
    for f3 in [0, 1, 4, 5, 6, 7]:
        await check(d, 'branch target', 0xfe0008e3 | f3 << 12,
                    0x1234, 0x5678, 0x100, 0xf0, branch=1)
    await check(d, 'JAL', 0xff1ff06f, 0x1234, 0x5678, 0x100, 0xf0, wb=2, jump=1)
    # Raw JALR sum remains odd: downstream target logic must clear bit 0.
    await check(d, 'JALR raw sum', 0xfff00067, 0x102, 0x5678, 0x800, 0x101,
                wb=2, jump=1, jalr=1)
