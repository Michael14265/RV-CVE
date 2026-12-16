import random
import cocotb
from cocotb.triggers import Timer
from test_main_decoder import DEFAULT


@cocotb.test()
async def operands_controls_and_pc_align(d):
    regs = [None] * 32
    regs[0] = 0
    pending = None
    names = list(DEFAULT) + ["rs1", "rs2", "rd", "immediate", "pc", "rs1_data", "rs2_data"]

    async def cycle(insn, pc, immediate=0, controls=None, wen=0, wr=0, data=0, fetch_fault=0):
        nonlocal pending
        before = {name: str(getattr(d, name).value) for name in names}
        d.clk.value = 0
        d.rst.value, d.in_valid.value, d.in_fetch_fault.value = 0, 1, fetch_fault
        d.instruction.value, d.instruction_pc.value = insn, pc
        d.wb_wen.value, d.wb_rd.value, d.wb_data.value = wen, wr, data
        await Timer(5, units="ns")
        for name in names:
            assert str(getattr(d, name).value) == before[name], name
        if wen and wr:
            regs[wr] = data
        a, b, rd = (insn >> 15) & 31, (insn >> 20) & 31, (insn >> 7) & 31
        current = DEFAULT | dict(vector_valid=0) | (controls or {}) | dict(rs1=a, rs2=b, rd=rd,
                    immediate=immediate & 0xffffffff, pc=pc, rs1_data=regs[a], rs2_data=regs[b], rs3_data=regs[rd])
        current['valid'] = 1
        current['ebreak'] = insn == 0x00100073
        current['fault'] = fetch_fault or (current['illegal'] and not current['ebreak'])
        d.clk.value = 1
        await Timer(5, units="ns")
        if pending is not None:
            for name, expected in pending.items():
                if expected is not None:
                    assert int(getattr(d, name).value) == expected, (name, pending, hex(insn))
        pending = current

    for r in range(32):
        await cycle(0x13, r*4, controls=dict(reg_write=1, alu_src_b_imm=1),
                    wen=1, wr=r, data=0x10000000 + 17*r)
    await cycle(0x1ffff << 15 | 0x200b, 128, 0x1ffff,
                dict(vector_valid=1, vector_funct3=2, vector_funct7=127))
    await cycle(2 << 25 | 5 << 20 | 4 << 15 | 3 << 7 | 0x100b, 132,
                controls=dict(vector_valid=1, vector_funct3=1, vector_funct7=2),
                wen=1, wr=3, data=0xcafe)
    rng = random.Random(85)
    for i in range(180):
        a, b, rd = [rng.randrange(32) for _ in range(3)]
        mode = i % 16
        imm = 0
        fields = (a << 15) | (b << 20) | (rd << 7)
        if mode == 0:  # ADD
            insn = fields | 0x33
            ctrl = dict(reg_write=1)
        elif mode == 1:  # SUB
            insn = fields | (32 << 25) | 0x33
            ctrl = dict(reg_write=1, alu_op=1)
        elif mode == 2:  # ADDI, varying sign and register bit fields.
            imm = rng.randrange(-2048, 2048)
            insn = ((imm & 4095) << 20) | (a << 15) | (rd << 7) | 0x13
            ctrl = dict(reg_write=1, alu_src_b_imm=1)
        elif mode == 3:  # LW
            imm = -16
            insn = 0xff000000 | (a << 15) | (2 << 12) | (rd << 7) | 3
            ctrl = dict(reg_write=1, mem_read=1, writeback_sel=1, alu_src_b_imm=1)
        elif mode == 4:  # SW
            imm = 12
            insn = (b << 20) | (a << 15) | (2 << 12) | (12 << 7) | 0x23
            ctrl = dict(mem_write=1, alu_src_b_imm=1)
        elif 5 <= mode <= 10:  # Every branch type, byte displacement +8.
            bit = mode - 5
            f3 = [0, 1, 4, 5, 6, 7][bit]
            imm = 8
            insn = (b << 20) | (a << 15) | (f3 << 12) | (4 << 8) | 0x63
            ctrl = dict(branch=1, branch_type=1 << bit, alu_src_a_pc=1, alu_src_b_imm=1)
        elif mode == 11:  # Illegal encoding immediately after a branch.
            insn = 0xffffffff
            ctrl = dict(illegal=1)
        elif mode == 12:  # JAL +8
            imm = 8
            insn = (8 << 20) | (rd << 7) | 0x6f
            ctrl = dict(reg_write=1, jump=1, writeback_sel=2, alu_src_a_pc=1, alu_src_b_imm=1)
        elif mode == 13:  # JALR -8
            imm = -8
            insn = (0xff8 << 20) | (a << 15) | (rd << 7) | 0x67
            ctrl = dict(reg_write=1, jump=1, jalr=1, writeback_sel=2, alu_src_b_imm=1)
        else:  # LUI / AUIPC
            imm = rng.getrandbits(20) << 12
            insn = imm | (rd << 7) | (0x37 if mode == 14 else 0x17)
            ctrl = dict(reg_write=1, alu_src_b_imm=1, alu_op=10 if mode == 14 else 0,
                        alu_src_a_pc=int(mode == 15))
        # Alternate A matches, B matches, unrelated writes, and writes to x0.
        wr = [(insn >> 15) & 31, (insn >> 20) & 31, rd, 0][i % 4]
        await cycle(insn, 0x80000000 + i*4, imm, ctrl,
                    wen=1, wr=wr, data=rng.getrandbits(32))
    await cycle(0x00100073, 0x7fc, controls=dict(illegal=1))
    await cycle(0x13, 0x800, controls=dict(reg_write=1, alu_src_b_imm=1), fetch_fault=1)
    await cycle(0x13, 0x1000, controls=dict(reg_write=1, alu_src_b_imm=1))
    await cycle(0x13, 0x1004, controls=dict(reg_write=1, alu_src_b_imm=1))
