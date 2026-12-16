import random
import cocotb
from cocotb.triggers import Timer
from execute_common import FIELDS, expected_result, expected_branch


@cocotb.test()
async def ingress_egress_and_metadata(d):
    rng = random.Random(0xe1e2)
    d.rst.value, d.in_valid.value = 0, 1
    d.in_fault.value, d.in_ebreak.value = 0, 0
    pending = None
    shared = ['rs1_data', 'rs2_data', 'immediate']
    outputs = [name + '_e1' for name in shared] + list(FIELDS) + [
        'alu_result', 'branch_taken_e', 'branch_target_e',
        'valid', 'fault', 'ebreak', 'redirect_request', 'redirect_target']

    async def cycle(fields):
        nonlocal pending
        before = {name: str(getattr(d, name).value) for name in outputs}
        d.clk.value = 0
        for name, value in fields.items():
            getattr(d, 'in_' + name).value = value
        await Timer(2, units='ns')
        for name in outputs:
            assert str(getattr(d, name).value) == before[name], ('before edge', name)
        d.clk.value = 1
        await Timer(2, units='ns')
        for name in shared:
            assert int(getattr(d, name + '_e1').value) == fields[name]
        if pending is not None:
            result = expected_result(pending)
            taken = expected_branch(pending)
            redirect = pending['jump'] or taken
            target = result & ~1 if pending['jalr'] else result
            bad_target = redirect and (target % 4 != 0 or target >= 2048)
            access = pending['mem_read'] or pending['mem_write']
            bad_data = access and (result % 4 != 0 or result >= 8192)
            expected_outputs = dict(alu_result=result, branch_target_e=result,
                                    branch_taken_e=taken, redirect_request=redirect,
                                    redirect_target=target, fault=bad_target or bad_data,
                                    valid=1, ebreak=0)
            for name, expected in (pending | expected_outputs).items():
                assert int(getattr(d, name).value) == expected, (name, expected, pending)
        held = {name: str(getattr(d, name).value) for name in outputs}
        # Disturb every input after ingress capture; neither ingress ALU operands
        # nor egress outputs may follow these changes before the next edge.
        for name, width in FIELDS.items():
            getattr(d, 'in_' + name).value = rng.getrandbits(width)
        await Timer(1, units='ns')
        for name in outputs:
            assert str(getattr(d, name).value) == held[name], ('after edge', name)
        pending = fields.copy()

    pairs = [(0, 0), (0xffffffff, 1), (0x7fffffff, 1), (0x80000000, 0xffffffff),
             (0x80000000, 31), (0xffffffff, 32), (0x12345678, 0x41f), (1, 0x80000000)]
    for op in range(16):
        for sa, sb in [(0, 0), (0, 1), (1, 0), (1, 1)]:
            for a, b in pairs:
                fields = {name: rng.getrandbits(width) for name, width in FIELDS.items()}
                fields.update(alu_op=op, alu_src_a_pc=sa, alu_src_b_imm=sb)
                fields['pc' if sa else 'rs1_data'] = a
                fields['immediate' if sb else 'rs2_data'] = b
                await cycle(fields)
    # Alternating branch outcomes and unique targets must advance together.
    for kind in [1, 2, 4, 8, 16, 32, 0, 3, 63]:
        for a, b in [(0, 0), (0, 1), (0xffffffff, 0), (0x80000000, 0x7fffffff)]:
            for enable, illegal in [(1, 0), (0, 0), (1, 1)]:
                fields = {name: 0 for name in FIELDS}
                fields.update(pc=0x1000 + kind*32 + enable*4, immediate=0xfffffff0,
                              rs1_data=a, rs2_data=b, branch_type=kind,
                              branch=enable, illegal=illegal, alu_src_a_pc=1, alu_src_b_imm=1)
                await cycle(fields)
    for _ in range(256):
        await cycle({name: rng.getrandbits(width) for name, width in FIELDS.items()})
    await cycle({name: 0 for name in FIELDS})  # Drain the final real vector.
