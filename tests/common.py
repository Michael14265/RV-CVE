import cocotb
from cocotb.triggers import Timer


async def tick(dut, **signals):
    dut.clk.value = 0
    for name, value in signals.items():
        getattr(dut, name).value = value
    await Timer(2500, units="ps")
    dut.clk.value = 1
    await Timer(2500, units="ps")


async def start(dut, names):
    dut.clk.value = 0
    for name in names.split():
        getattr(dut, name).value = 0
    dut.rst.value = 1
    # AMD glbl asserts startup reset for 100 ns.
    await Timer(110, units="ns")
    await tick(dut)
    await tick(dut, rst=0)


def product(a, b):
    def signed16(x):
        x &= 0xffff
        return x - 0x10000 if x & 0x8000 else x
    return (signed16(a) * signed16(b)) & 0xffffffff


def byte_address(bank, row, lanes):
    """Local byte address for an interleaved bank/row pair."""
    return 4 * (row * lanes + bank)
