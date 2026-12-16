import os
import cocotb
from cocotb.triggers import Timer
from common import start, tick


def assert_idle(d):
    for signal in (d.busy, d.vector_op_active, d.vector_ren, d.vector_wen,
                   d.dsp_enable, d.accumulate, d.reduce_enable):
        assert int(signal.value) == 0, signal._name


@cocotb.test()
async def row_streams(d):
    lanes = int(os.environ['LANECOUNT'])
    stride = 4 * lanes
    await start(d, 'valid funct3 funct7 immediate rs1 rs2 rs3')

    for rows in (1, 3, 8, 128):
        await tick(d, valid=1, funct3=2, immediate=rows*lanes)
        assert_idle(d)
        for op in range(6):
            for vx in (0, 1):
                latency = 5 if op == 2 else 4
                await tick(d, valid=1, funct3=vx, funct7=op, rs1=0xdeadbeef if vx else stride,
                           rs2=160*stride, rs3=(512-rows)*stride)
                for i in range(rows + latency):
                    assert int(d.busy.value) == int(d.vector_op_active.value) == 1
                    assert int(d.vector_alu_op.value) == op
                    assert int(d.use_scalar_a.value) == vx
                    assert int(d.vector_ren.value) == (i < rows)
                    assert int(d.vector_wen.value) == (i >= latency)
                    assert int(d.dsp_enable.value) == (0 < i < rows+latency-1)
                    assert int(d.accumulate.value) == int(d.reduce_enable.value) == 0
                    if vx:
                        assert int(d.scalar_a.value) == 0xbeef
                    if i < rows:
                        assert int(d.vector_rdaddr_b.value) == 160+i
                        assert int(d.vector_rdaddr_a.value) == (160 if vx else 1)+i
                    if i >= latency:
                        assert int(d.vector_wraddr.value) == 512-rows+i-latency
                    await tick(d, valid=0, funct7=0, rs1=0, rs2=0, rs3=0)
                assert_idle(d)
    await tick(d, valid=1, funct3=0, funct7=2, rs2=160*stride, rs3=320*stride)
    for _ in range(7):
        await tick(d, valid=0)
    assert int(d.vector_wen.value)
    await tick(d, rst=1)
    assert_idle(d)
    assert int(d.vl.value) == 0


@cocotb.test()
async def macc_reduction_schedule(d):
    lanes = int(os.environ['LANECOUNT'])
    levels = lanes.bit_length() - 1
    stride = 4 * lanes
    await start(d, 'valid funct3 funct7 immediate rs1 rs2 rs3')
    for rows in (1, 2, 16):
        await tick(d, valid=1, funct3=2, immediate=rows*lanes)
        for vx in (0, 1):
            assert_idle(d)
            await tick(d, valid=1, funct3=vx, funct7=6, rs1=0xabcd if vx else 0,
                       rs2=16*stride, rs3=512*stride-4)
            last = rows+4+levels
            for edge in range(last+1):
                assert int(d.busy.value) == int(d.vector_op_active.value) == 1
                assert int(d.vector_alu_op.value) == 6
                assert int(d.vector_ren.value) == (edge < rows)
                assert int(d.dsp_enable.value) == (1 <= edge <= rows+3)
                assert int(d.accumulate.value) == (5 <= edge <= rows+3)
                assert int(d.reduce_enable.value) == (edge == rows+4)
                assert int(d.vector_wen.value) == (edge == last)
                assert int(d.vector_wraddr.value) == 511
                assert int(d.vector_wrbank.value) == lanes-1
                if edge < rows:
                    assert int(d.vector_rdaddr_b.value) == 16+edge
                    assert int(d.vector_rdaddr_a.value) == (16 if vx else 0)+edge
                await tick(d, valid=0, rs3=0, funct7=0)
            assert_idle(d)


@cocotb.test()
async def busy_commands_and_restart(d):
    lanes = int(os.environ['LANECOUNT'])
    stride = 4 * lanes
    await start(d, 'valid funct3 funct7 immediate rs1 rs2 rs3')
    assert_idle(d)
    await tick(d, valid=1, funct3=2, immediate=2*lanes)
    assert_idle(d)
    await tick(d, valid=1, funct3=0, funct7=0, rs2=2*stride, rs3=4*stride)

    # A two-row ADD owns E0 through E5. Try changing VL during reads
    # and replacing the operation up to and including the last write.
    for edge in range(6):
        assert int(d.busy.value) == int(d.vector_op_active.value) == 1
        assert int(d.vector_alu_op.value) == 0
        assert int(d.vector_ren.value) == (edge < 2)
        assert int(d.vector_wen.value) == (edge >= 4)
        if edge >= 4:
            assert int(d.vector_wraddr.value) == edge
        await tick(d, valid=1, funct3=2 if edge < 2 else 1, immediate=8*lanes,
                   funct7=2, rs1=123, rs2=10*stride, rs3=20*stride)
    assert_idle(d)
    assert int(d.vl.value) == 2*lanes

    # The first idle edge accepts a new VMACC. Reset at reduction start,
    # which is also the write cycle for a single lane.
    await tick(d, valid=1, funct3=0, funct7=6, rs1=0, rs2=2*stride, rs3=4*stride)
    for edge in range(6):
        assert int(d.busy.value) == 1
        assert int(d.vector_alu_op.value) == 6
        assert int(d.vector_ren.value) == (edge < 2)
        await tick(d, valid=0)
    assert int(d.reduce_enable.value) == 1
    assert int(d.vector_wen.value) == (lanes == 1)
    await tick(d, rst=1, valid=1, funct3=2, immediate=8*lanes)
    assert_idle(d)
    assert int(d.vl.value) == 0
    await tick(d, rst=0, valid=0)
    assert_idle(d)


@cocotb.test()
async def registered_requests(d):
    lanes = int(os.environ['LANECOUNT'])
    await start(d, 'valid funct3 funct7 immediate rs1 rs2 rs3')
    await tick(d, valid=1, funct3=2, immediate=2*lanes)
    await tick(d, valid=1, funct3=1, funct7=2, rs1=7, rs2=16*lanes, rs3=32*lanes)
    outputs = ('busy vector_op_active vector_ren vector_wen dsp_enable accumulate '
               'reduce_enable vector_rdaddr_a vector_rdaddr_b vector_wraddr '
               'vector_wrbank vector_alu_op scalar_a use_scalar_a').split()

    def snapshot():
        return {name: int(getattr(d, name).value) for name in outputs}

    # Change command inputs on each falling edge, including during the two writes.
    for edge in range(7):
        held = snapshot()
        d.clk.value = 0
        d.valid.value = edge % 2
        d.funct3.value = edge % 3
        d.funct7.value = edge
        d.rs1.value = d.rs2.value = d.rs3.value = edge * 4 * lanes
        await Timer(1, units='ns')
        assert snapshot() == held
        await tick(d)
    assert_idle(d)
