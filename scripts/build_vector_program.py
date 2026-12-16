"""Four-lane ROM exercising every vector operation and both operand modes."""
from build_scalar_programs import Program, ELEMENT_OPS

LANES = 4


def schedule_slots(op, vl, dst, src_a, src_b):
    """Check the software contract and count intervening instruction slots."""
    assert 0 < vl < (1 << 17) and vl % LANES == 0
    sources = [src_b] if op.endswith('.vx') else [src_a, src_b]
    macc = op.startswith('vmacc.')
    size = 4 if macc else 4*vl
    assert dst % (4 if macc else 4*LANES) == 0
    assert 0 <= dst and dst + size <= 2048*LANES
    for base in sources:
        assert base % (4 * LANES) == 0
        assert 0 <= base and base + 4 * vl <= 2048 * LANES
        assert dst + size <= base or base + 4*vl <= dst
    if macc:
        return vl // LANES + 5 + (LANES.bit_length() - 1)
    return vl // LANES + (5 if op.startswith('vmul') else 4)


def main():
    p = Program()
    # Fill two 32-word arrays using batches of independent scalar instructions.
    values = [((i * 369 + 47) % 4096) - 2048 for i in range(64)]
    values[:4] = [-1, 0, 1, -2048]
    for base in range(0, 64, 8):
        for i in range(8):
            p.emit('addi', i+1, 0, values[base+i])
        for i in range(8):
            p.emit('sw', i+1, 0, 4*(base+i))

    # x1 and x2 address A and B. x3 is the broadcast scalar.
    bases = {1: 0, 2: 128, 3: -37}
    for reg, value in bases.items():
        p.emit('addi', reg, 0, value)
    # Each operation gets a distinct destination for full readback after halt.
    ops = ['vmul.vv', 'vadd.vx', 'vsub.vv']
    ops += [name + suffix for name in ELEMENT_OPS for suffix in ('.vv', '.vx')
            if name + suffix not in ops]
    ops.append('vmul.vx')  # reconfigure VL for a single-row operation
    for i in range(len(ops)):
        bases[4+i] = 256+128*i
        p.emit('addi', 4+i, 0, bases[4+i])

    vl = 32
    p.emit('vsetvl', vl)
    for i, op in enumerate(ops):
        if i == len(ops)-1:
            vl = LANES
            p.emit('vsetvl', vl)
        # Chain the first three operations. All others use the original arrays.
        lhs = 3 if op.endswith('.vx') else (5 if i == 2 else 1)
        rhs = 4 if i == 1 else 2
        p.label(f'op_{i}')
        p.emit(op, 4+i, lhs, rhs)
        slots = schedule_slots(op, vl, bases[4+i], bases[lhs], bases[rhs])
        p.emit('addi', 20, 0, i+1)  # useful scalar work while the lanes run
        p.nops(slots-1)
    p.emit('lw', 21, 16, 12)  # Keep the original padding. LW could start one slot earlier.
    p.label('stop')
    p.emit('ebreak')
    p.emit('vmul.vv', 4, 1, 2)  # must never issue
    p.write('vector_smoke', dict(operations=ops, inputs=values, scalar=bases[3]),
            generator='build_vector_program.py')


if __name__ == '__main__':
    main()
