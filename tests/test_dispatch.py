import os
import cocotb
from common import start, tick


@cocotb.test()
async def row_streams(d):
    lanes = int(os.environ['LANECOUNT'])
    stride = 4 * lanes
    await start(d, 'valid funct3 funct7 immediate rs1 rs2 rs3')

    def idle():
        for signal in (d.busy, d.vector_op_active, d.vector_ren, d.vector_wen, d.dsp_enable):
            assert int(signal.value) == 0

    for rows in (1, 3, 8, 128):
        await tick(d, valid=1, funct3=2, immediate=rows*lanes)
        idle()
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
                    if vx:
                        assert int(d.scalar_a.value) == 0xbeef
                    if i < rows:
                        assert int(d.vector_rdaddr_b.value) == 160+i
                        assert int(d.vector_rdaddr_a.value) == (160 if vx else 1)+i
                    if i >= latency:
                        assert int(d.vector_wraddr.value) == 512-rows+i-latency
                    await tick(d, valid=0, funct7=0, rs1=0, rs2=0, rs3=0)
                idle()
    await tick(d, valid=1, funct3=0, funct7=2, rs2=160*stride, rs3=320*stride)
    for _ in range(7):
        await tick(d, valid=0)
    assert int(d.vector_wen.value)
    await tick(d, rst=1)
    idle()
    assert int(d.vl.value) == 0
