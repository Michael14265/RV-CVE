import cocotb
from cocotb.triggers import Timer

DEFAULT = dict(reg_write=0, mem_read=0, mem_write=0, alu_op=0,
               alu_src_a_pc=0, alu_src_b_imm=0, writeback_sel=0,
               branch=0, jump=0, jalr=0, branch_type=0, illegal=0)


OUTPUTS = list(DEFAULT) + ["rs1", "rs2", "rd", "immediate"]


async def capture(d, instruction):
    # Outputs must hold through falling edges and input changes, then update
    # together on the rising edge. Strings also allow initial unknown values.
    before = {name: str(getattr(d, name).value) for name in OUTPUTS}
    d.clk.value = 0
    d.instruction.value = instruction
    await Timer(1, units="ns")
    for name in OUTPUTS:
        assert str(getattr(d, name).value) == before[name], ("changed before rising edge", name)
    d.clk.value = 1
    await Timer(1, units="ns")


@cocotb.test()
async def all_supported_instructions(d):
    # Explicit ISA operation table: mnemonic, funct3, funct7, ALU control.
    register_ops = [
        ("ADD", 0, 0, 0), ("SUB", 0, 32, 1), ("SLL", 1, 0, 2),
        ("SLT", 2, 0, 3), ("SLTU", 3, 0, 4), ("XOR", 4, 0, 5),
        ("SRL", 5, 0, 6), ("SRA", 5, 32, 7), ("OR", 6, 0, 8), ("AND", 7, 0, 9),
    ]
    cases = []
    fields = (7 << 7) | (9 << 15) | (13 << 20)
    for name, f3, f7, alu in register_ops:
        cases.append((name, 0x33 | fields | (f3 << 12) | (f7 << 25),
                      0, dict(reg_write=1, alu_op=alu)))
    for name, f3, alu in [("ADDI", 0, 0), ("SLTI", 2, 3), ("SLTIU", 3, 4),
                          ("XORI", 4, 5), ("ORI", 6, 8), ("ANDI", 7, 9)]:
        insn = 0x13 | (7 << 7) | (9 << 15) | (f3 << 12) | (0xff0 << 20)
        cases.append((name, insn, 0xfffffff0,
                      dict(reg_write=1, alu_op=alu, alu_src_b_imm=1)))
    for name, f3, f7, alu in [("SLLI", 1, 0, 2), ("SRLI", 5, 0, 6), ("SRAI", 5, 32, 7)]:
        insn = 0x13 | fields | (f3 << 12) | (f7 << 25)
        cases.append((name, insn, (f7 << 5) | 13,
                      dict(reg_write=1, alu_op=alu, alu_src_b_imm=1)))
    for name, f3 in [("LW", 2)]:
        cases.append((name, 0xff048383 | (f3 << 12), 0xfffffff0,
                      dict(reg_write=1, mem_read=1, writeback_sel=1,
                           alu_src_b_imm=1)))
    for name, f3 in [("SW", 2)]:
        # Store x13 at rs1 - 16.
        insn = 0x23 | (16 << 7) | (9 << 15) | (13 << 20) | (127 << 25) | (f3 << 12)
        cases.append((name, insn, 0xfffffff0,
                      dict(mem_write=1, alu_src_b_imm=1)))
    for name, f3 in [("BEQ", 0), ("BNE", 1), ("BLT", 4), ("BGE", 5), ("BLTU", 6), ("BGEU", 7)]:
        # Offset -16, encoded in the B-format's split fields.
        insn = 0x63 | (1 << 7) | (8 << 8) | (9 << 15) | (13 << 20) | (63 << 25) | (1 << 31) | (f3 << 12)
        cases.append((name, insn, 0xfffffff0,
                      dict(branch=1, branch_type=1 << [0, 1, 4, 5, 6, 7].index(f3), alu_src_a_pc=1, alu_src_b_imm=1)))
    cases += [
        ("LUI", 0xabcde3b7, 0xabcde000, dict(reg_write=1, alu_op=10, alu_src_b_imm=1)),
        ("AUIPC", 0xabcde397, 0xabcde000, dict(reg_write=1, alu_src_a_pc=1, alu_src_b_imm=1)),
        ("JAL", 0xff1ff3ef, 0xfffffff0, dict(reg_write=1, jump=1, writeback_sel=2, alu_src_a_pc=1, alu_src_b_imm=1)),
        ("JALR", 0xff0483e7, 0xfffffff0, dict(reg_write=1, jump=1, jalr=1, writeback_sel=2, alu_src_b_imm=1)),
    ]
    assert len(cases) == 31
    for name, insn, imm, controls in cases:
        await capture(d, insn)
        for signal, expected in (DEFAULT | controls | dict(vector_valid=0, immediate=imm)).items():
            assert int(getattr(d, signal).value) == expected, (name, signal, expected)
        assert int(d.rs1.value) == (insn >> 15) & 31
        assert int(d.rs2.value) == (insn >> 20) & 31
        assert int(d.rd.value) == (insn >> 7) & 31

    # Legal writes to x0 (NOP and JAL x0) remain legal; the register file discards them.
    for insn in [0x00000013, 0x0000006f]:
        await capture(d, insn)
        assert int(d.illegal.value) == 0
        assert int(d.rd.value) == 0


@cocotb.test()
async def rejects_unsupported_encodings(d):
    # Valid (funct3, funct7) pairs for the encoding-constrained ALU families.
    reg_valid = {(f3, 0) for f3 in range(8)} | {(0, 32), (5, 32)}
    imm_valid = {(f3, f7) for f3 in (0, 2, 3, 4, 6, 7) for f7 in range(128)}
    imm_valid |= {(1, 0), (5, 0), (5, 32)}
    patterns = [(op | (f3 << 12) | (f7 << 25), (f3, f7) in legal)
                for op, legal in [(0x33, reg_valid), (0x13, imm_valid)]
                for f3 in range(8) for f7 in range(128)]
    for op, legal_f3 in [(0x03, {2}), (0x23, {2}),
                         (0x63, {0, 1, 4, 5, 6, 7}), (0x67, {0})]:
        patterns += [(op | (f3 << 12), f3 in legal_f3) for f3 in range(8)]
    # Every unimplemented opcode, including compressed prefixes, MISC-MEM, SYSTEM.
    patterns += [(op, False) for op in range(128)
                 if op not in {0x0b, 0x03, 0x13, 0x17, 0x23, 0x33, 0x37, 0x63, 0x67, 0x6f}]
    patterns += [(insn, False) for insn in [0x0ff0000f, 0x0000100f, 0x00000073,
                                            0x00100073, 0x300110f3, 0x30200073, 0xffffffff]]
    for insn, legal in patterns:
        await capture(d, insn)
        assert int(d.illegal.value) == (not legal), hex(insn)
        if not legal:
            for signal in ["reg_write", "mem_read", "mem_write", "branch", "jump", "jalr", "immediate"]:
                assert int(getattr(d, signal).value) == 0, (hex(insn), signal)

    for f3 in range(8):
        for f7 in range(128):
            for rd in (0, 17):
                word = f7 << 25 | 0x3ff << 15 | f3 << 12 | rd << 7 | 0x0b
                legal = (f3 < 2 and f7 <= 5) or (f3 == 2 and rd == 0)
                await capture(d, word)
                expected = DEFAULT | dict(vector_valid=legal, illegal=not legal,
                                          vector_funct3=f3, vector_funct7=f7,
                                          immediate=word >> 15 if legal and f3 == 2 else 0)
                for name, value in expected.items():
                    assert int(getattr(d, name).value) == value, (hex(word), name)
