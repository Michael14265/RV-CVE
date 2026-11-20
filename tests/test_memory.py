import cocotb
from common import start, tick


@cocotb.test()
async def replicated_reads_and_writes(d):
    await start(d, "ren rdaddr_a rdaddr_b wraddr wen wdata")
    words = {0: 0x12345678, 1: 0xffffffff, 17: 0x80000000, 510: 0x55aa55aa, 511: 0xa55a1234}
    for addr, value in words.items():
        await tick(d, wen=1, wraddr=addr, wdata=value)
    for a, b in zip(words, reversed(words)):
        await tick(d, wen=0, ren=1, rdaddr_a=a, rdaddr_b=b)
        assert int(d.rdata_a.value) == words[a]
        assert int(d.rdata_b.value) == words[b]
    # Both independent reads continue while a third location is written.
    await tick(d, wen=1, wraddr=17, wdata=0xdeadbeef, rdaddr_a=0, rdaddr_b=511)
    assert int(d.rdata_a.value) == words[0]
    assert int(d.rdata_b.value) == words[511]
    await tick(d, wen=0, rdaddr_a=17, rdaddr_b=17, wdata=0)
    assert int(d.rdata_a.value) == int(d.rdata_b.value) == 0xdeadbeef
    await tick(d, ren=0, rdaddr_a=1, rdaddr_b=1)
    assert int(d.rdata_a.value) == int(d.rdata_b.value) == 0xdeadbeef
    # Reset inhibits a write and preserves memory contents.
    await tick(d, rst=1, wen=1, wraddr=17, wdata=0)
    await tick(d, rst=0, wen=0, ren=1, rdaddr_a=17, rdaddr_b=17)
    assert int(d.rdata_a.value) == int(d.rdata_b.value) == 0xdeadbeef
