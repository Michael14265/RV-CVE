"""Four-lane, 64-tap signed FIR demo with two overlapping sample windows."""
from build_scalar_programs import Program
from build_vector_program import LANES, schedule_slots


def main():
    p = Program()
    # Newest sample first. Both arrays stress high accumulator bits. Include
    # nonmultiples of 64 so truncation affects the final signed results.
    samples = [4096 * (5 + i % 3) * (-1 if i % 2 else 1) for i in range(68)]
    taps = [4096 * (2 + min(i, 63-i)//6) * (1 if i % 2 else -1) for i in range(64)]
    samples[0], samples[4], taps[0] = 1025, -1435, -919
    guards = [91, 92, 93, 94, 95, 96, 97, 98]
    words = samples + taps + guards
    for base in range(0, len(words), 10):
        batch = words[base:base+10]
        for reg, x in enumerate(batch, 1):
            assert -32768 <= x <= 32767
            if -2048 <= x <= 2047:
                p.emit('addi', reg, 0, x)
            else:
                assert x % 4096 == 0
                p.emit('lui', reg, (x >> 12) & 0xfffff)
        for reg in range(1, len(batch)+1):
            p.emit('sw', reg, 0, 4*(base+reg-1))

    # x1 and x2 are the two window bases. The scalar is in x4.
    regs = {1: 0, 2: 16, 3: 272, 4: -713, 5: 532, 6: 536, 7: 540,
            8: 544, 9: 560, 10: 576}
    for reg, value in regs.items():
        p.emit('addi', reg, 0, value)
    p.nops(4)
    vl = 0

    def run(op, length, dst, a, b):
        nonlocal vl
        if vl != length:
            vl = length
            p.emit('vsetvl', vl)
        slots = schedule_slots(op, vl, regs[dst], regs[a], regs[b])
        if op.startswith('vmacc'):
            assert vl // LANES <= 16  # 36-bit partial sums for 16x16 products
        p.emit(op, dst, a, b)
        p.nops(slots)

    run('vmul.vv', 4, 9, 1, 3)  # Seed P with unrelated values.
    run('vmacc.vv', 64, 5, 2, 3)
    run('vmacc.vv', 64, 6, 1, 3)
    run('vmacc.vx', 64, 7, 4, 3)
    run('vmacc.vv', 4, 8, 1, 3)
    run('vadd.vv', 4, 10, 1, 3)
    for i in range(4):
        p.emit('lw', 20+i, 5, 4*i)
    p.label('stop')
    p.emit('ebreak')
    p.write('fir64', dict(samples=samples, taps=taps, scalar=regs[4], guards=guards),
            generator='build_fir_program.py')


if __name__ == '__main__':
    main()
