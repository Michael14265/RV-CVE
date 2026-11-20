"""Scoreboard helpers shared by execute and decode/execute tests."""
from test_alu import reference
from branch_reference import taken

FIELDS = {
    'pc': 32,
    'rs1_data': 32,
    'rs2_data': 32,
    'rs1': 5,
    'rs2': 5,
    'rd': 5,
    'immediate': 32,
    'reg_write': 1,
    'mem_read': 1,
    'mem_write': 1,
    'alu_op': 4,
    'alu_src_a_pc': 1,
    'alu_src_b_imm': 1,
    'writeback_sel': 2,
    'branch': 1,
    'jump': 1,
    'jalr': 1,
    'branch_type': 6,
    'illegal': 1,
}


def expected_result(fields):
    a = fields['pc'] if fields['alu_src_a_pc'] else fields['rs1_data']
    b = fields['immediate'] if fields['alu_src_b_imm'] else fields['rs2_data']
    return reference(fields['alu_op'], a, b)


def expected_branch(fields):
    return taken(fields['branch_type'], fields['rs1_data'], fields['rs2_data'],
                 fields['branch'] and not fields['illegal'])
