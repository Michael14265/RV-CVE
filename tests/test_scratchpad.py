import os
import cocotb
from common import start, tick, byte_address, product


@cocotb.test()
async def scalar_banks_and_broadcast_multiply(d):
    count = int(os.environ.get("LANECOUNT", "4"))
    await start(d, PORT_INPUTS)
    d.vector_alu_op.value = 2
    pairs = [(0xdead0000 | ((-32768 + 97*b) & 0xffff), 0xbeef0000 | (b+1)) for b in range(count)]
    for bank, (a, b) in enumerate(pairs):
        for offset, value in [(0, a), (511, b), (17, 0x12340000+bank)]:
            await tick(d, scalar_wen=1, scalar_wraddr=byte_address(bank, offset, count), scalar_wdata=value)
    # Back-to-back scalar requests exercise registered bank selection.
    for bank in reversed(range(count)):
        await tick(d, scalar_wen=0, scalar_ren=1, scalar_rdaddr=byte_address(bank, 0, count))
        assert int(d.scalar_rdata.value) == pairs[bank][0]
        await tick(d, scalar_rdaddr=byte_address(bank, 511, count))
        assert int(d.scalar_rdata.value) == pairs[bank][1]
    # E0 memory read; E1-E4 advance; E5 explicitly store every lane's result.
    await tick(d, scalar_ren=0, access_owner=2, vector_ren=1, vector_rdaddr_a=0, vector_rdaddr_b=511)
    for _ in range(4):
        await tick(d, vector_ren=0, dsp_enable=1)
    await tick(d, dsp_enable=0, vector_wen=1, vector_wraddr=510)
    await tick(d, vector_wen=0, access_owner=0)
    for bank in range(count):
        for offset, expected in [(510, product(*pairs[bank])), (17, 0x12340000+bank), (0, pairs[bank][0]), (511, pairs[bank][1])]:
            await tick(d, scalar_ren=1, scalar_rdaddr=byte_address(bank, offset, count))
            assert int(d.scalar_rdata.value) == expected, (bank, offset)
    # Reuse the destination as BOTH sources to prove both replicas were updated.
    await tick(d, scalar_ren=0, access_owner=2, vector_ren=1, vector_rdaddr_a=510, vector_rdaddr_b=510)
    for _ in range(4):
        await tick(d, vector_ren=0, dsp_enable=1)
    await tick(d, dsp_enable=0, vector_wen=1, vector_wraddr=509)
    await tick(d, vector_wen=0, access_owner=0)
    for bank in range(count):
        value = product(*pairs[bank])
        await tick(d, scalar_ren=1, scalar_rdaddr=byte_address(bank, 509, count))
        assert int(d.scalar_rdata.value) == product(value, value)


PORT_INPUTS = ('scalar_ren scalar_wen scalar_rdaddr scalar_wraddr scalar_wdata '
               'global_ren global_wen global_rdaddr global_wraddr global_wdata '
               'access_owner vector_ren vector_wen vector_rdaddr_a vector_rdaddr_b '
               'vector_wraddr dsp_enable scalar_a use_scalar_a vector_alu_op accumulate reduce_enable vector_wrbank')


@cocotb.test()
async def external_owners_and_interleaving(d):
    import random
    from cocotb.triggers import Timer
    count = int(os.environ.get('LANECOUNT', '4'))
    await start(d, PORT_INPUTS)
    d.vector_alu_op.value = 2
    memory = {}
    # Each client writes distinct patterns; both must see one shared memory.
    for row in [0, 1, 17, 510, 511]:
        for bank in range(count):
            addr = byte_address(bank, row, count)
            owner = (row + bank) & 1
            prefix = 'global' if owner else 'scalar'
            value = 0xa5000000 | row << 8 | bank
            await tick(d, **(dict(access_owner=owner, scalar_wen=0, global_wen=0) |
                            {prefix+'_wen': 1, prefix+'_wraddr': addr, prefix+'_wdata': value}))
            memory[addr] = value
    # Sequential word addresses exercise low-bit bank selection, then next row.
    for addr in list(range(0, 8*count, 4)) + list(reversed(sorted(memory))):
        owner = (addr // 4) & 1
        prefix = 'global' if owner else 'scalar'
        await tick(d, access_owner=owner, scalar_wen=0, global_wen=0,
                   scalar_ren=1, global_ren=1, scalar_rdaddr=addr, global_rdaddr=addr,
                   # Inactive FU requests must have no effect.
                   vector_ren=1, vector_wen=1, vector_wraddr=17, dsp_enable=1)
        assert int(getattr(d, prefix+'_rdata').value) == memory[addr]
        assert int(d.scalar_rvalid.value) == (owner == 0)
        assert int(d.global_rvalid.value) == (owner == 1)
        # Changing owner between edges cannot reroute the outstanding result.
        d.access_owner.value = 1-owner
        await Timer(1, units='ns')
        assert int(getattr(d, prefix+'_rdata').value) == memory[addr]
        assert int(getattr(d, prefix+'_rvalid').value) == 1

    rng = random.Random(0x413)
    addresses = sorted(memory)
    # Back-to-back reads/writes, same-bank different-row and different-bank
    # accesses, and ignored requests from the unselected external client.
    for _ in range(300):
        owner = rng.randrange(4)
        rd, wr = rng.sample(addresses, 2)
        ren, wen = rng.randrange(2), rng.randrange(2)
        value = rng.getrandbits(32)
        prefix = 'global' if owner == 1 else 'scalar'
        inactive = 'scalar' if owner == 1 else 'global'
        signals = dict(access_owner=owner, vector_ren=0, vector_wen=0, dsp_enable=0)
        signals.update({prefix+'_ren': ren, prefix+'_wen': wen,
                        prefix+'_rdaddr': rd, prefix+'_wraddr': wr, prefix+'_wdata': value,
                        inactive+'_ren': 1, inactive+'_wen': 1,
                        inactive+'_rdaddr': 3, inactive+'_wraddr': addresses[0],
                        inactive+'_wdata': 0xdeadbeef})
        await tick(d, **signals)
        assert int(d.scalar_rvalid.value) == (owner == 0 and ren)
        assert int(d.global_rvalid.value) == (owner == 1 and ren)
        if owner < 2:
            if ren:
                assert int(getattr(d, prefix+'_rdata').value) == memory[rd]
            if wen:
                memory[wr] = value
    # Reset must suppress selected accesses too, without erasing memory.
    for owner in [0, 1]:
        await tick(d, rst=1, access_owner=owner, scalar_ren=1, global_ren=1,
                   scalar_wen=1, global_wen=1, scalar_rdaddr=0, global_rdaddr=0,
                   scalar_wraddr=0, global_wraddr=0, scalar_wdata=0, global_wdata=0)
        assert int(d.scalar_rvalid.value) == int(d.global_rvalid.value) == 0
    for addr, expected in memory.items():
        await tick(d, rst=0, access_owner=1, scalar_wen=0, global_wen=0,
                   global_ren=1, global_rdaddr=addr)
        assert int(d.global_rvalid.value) == 1
        assert int(d.global_rdata.value) == expected, (addr, expected)
    await tick(d, access_owner=3)
    assert int(d.scalar_rvalid.value) == int(d.global_rvalid.value) == 0


@cocotb.test()
async def fu_pipeline_freezes_without_ownership(d):
    count = int(os.environ.get('LANECOUNT', '4'))
    await start(d, PORT_INPUTS)
    d.vector_alu_op.value = 2
    for bank in range(count):
        for row, value in [(0, bank+2), (1, 7), (17, 0x12345678)]:
            await tick(d, access_owner=1, global_wen=1,
                       global_wraddr=byte_address(bank, row, count), global_wdata=value)
    await tick(d, access_owner=2, global_wen=0, vector_ren=1,
               vector_rdaddr_a=0, vector_rdaddr_b=1)
    for _ in range(2):
        await tick(d, vector_ren=0, dsp_enable=1)
    # DSP enable stays asserted, but scalar/global/idle owners must freeze all DSPs.
    for owner in [0, 1, 3, 0, 1, 3]:
        await tick(d, access_owner=owner, scalar_ren=1, global_ren=1,
                   scalar_rdaddr=byte_address(0, 17, count),
                   global_rdaddr=byte_address(0, 17, count))
    await tick(d, access_owner=2, scalar_ren=0, global_ren=0)  # Third advance.
    await tick(d, dsp_enable=0, vector_wen=1, vector_wraddr=510)  # Still reset result.
    await tick(d, dsp_enable=1, vector_wen=0)  # Fourth advance: original operands.
    await tick(d, dsp_enable=0, vector_wen=1, vector_wraddr=511)
    for bank in range(count):
        for row, expected in [(510, 0), (511, (bank+2)*7), (17, 0x12345678)]:
            await tick(d, access_owner=0, vector_wen=0, scalar_ren=1,
                       scalar_rdaddr=byte_address(bank, row, count))
            assert int(d.scalar_rdata.value) == expected, (bank, row)


@cocotb.test()
async def all_native_operations(d):
    from common import vector_result
    count = int(os.environ['LANECOUNT'])
    await start(d, PORT_INPUTS)
    pairs = [(0xcafe8000+17*k, 0xbeef7fff-29*k) for k in range(count)]
    for bank, pair in enumerate(pairs):
        for row, word in enumerate(pair):
            await tick(d, scalar_wen=1, scalar_wraddr=byte_address(bank, row, count),
                       scalar_wdata=word)
    for op in range(6):
        for vx in (0, 1):
            await tick(d, access_owner=2, scalar_wen=0, scalar_ren=0, vector_ren=1,
                       vector_rdaddr_a=vx, vector_rdaddr_b=1, vector_alu_op=op,
                       use_scalar_a=vx, scalar_a=0x8123)
            for _ in range(4 if op == 2 else 3):
                await tick(d, vector_ren=0, dsp_enable=1)
            await tick(d, dsp_enable=0, vector_wen=1, vector_wraddr=2)
            for bank, (a, b) in enumerate(pairs):
                await tick(d, access_owner=0, vector_wen=0, scalar_ren=1,
                           scalar_rdaddr=byte_address(bank, 2, count))
                expected = vector_result(op, 0x8123 if vx else a, b)
                assert int(d.scalar_rdata.value) == expected, (op, vx, bank)


@cocotb.test()
async def reduction_writeback(d):
    """Stress the 36th bit of each partial and preserve adjacent banks."""
    count = int(os.environ['LANECOUNT'])
    levels = count.bit_length()-1
    await start(d, PORT_INPUTS)
    for row in range(16):
        for bank in range(count):
            await tick(d, scalar_wen=1, scalar_wraddr=byte_address(bank, row, count),
                       scalar_wdata=0x8000)
    expected = [0x12340000+b for b in range(count)]
    for b, word in enumerate(expected):
        await tick(d, scalar_wraddr=byte_address(b, 511, count), scalar_wdata=word)

    for vx, rows, dest in ((0, 16, count-1), (1, 1, 0)):
        last = rows + 4 + levels
        for edge in range(last+1):
            addr = edge if edge < rows else 0
            await tick(d, access_owner=2, scalar_wen=0, scalar_ren=0,
                       vector_alu_op=6, use_scalar_a=vx, scalar_a=32767,
                       vector_ren=int(edge < rows), vector_rdaddr_a=addr, vector_rdaddr_b=addr,
                       dsp_enable=int(1 <= edge < rows+4), accumulate=int(5 <= edge < rows+4),
                       reduce_enable=int(edge == rows+4), vector_wen=int(edge == last),
                       vector_wraddr=511, vector_wrbank=dest)
        total = (32767 if vx else -32768) * -32768 * rows * count
        expected[dest] = (total >> (4+levels)) & 0xffffffff
        for b, word in enumerate(expected):
            await tick(d, access_owner=0, vector_wen=0, reduce_enable=0,
                       scalar_ren=1, scalar_rdaddr=byte_address(b, 511, count))
            assert int(d.scalar_rdata.value) == word, (vx, b, word, d.scalar_rdata.value)
