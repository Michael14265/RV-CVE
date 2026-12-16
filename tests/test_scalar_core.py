import json
import os
from pathlib import Path
import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def program_and_restart(d):
    program = Path(os.environ['PROGRAM_EXPECTED'])
    expected = json.loads(program.read_text())
    for name in 'global_ren global_wen global_rdaddr global_wraddr global_wdata'.split():
        getattr(d, name).value = 0
    d.clk.value = 0
    d.rst.value = 1
    await Timer(110, units='ns')

    async def edge():
        d.clk.value = 0
        await Timer(5, units='ns')
        writes, stores = [], []
        if not int(d.rst.value):
            if int(d.wb_wen.value):
                writes.append([int(d.wb_rd.value), int(d.wb_data.value)])
            if int(d.scalar_wen.value):
                stores.append([int(d.e_result.value), int(d.e_rs2.value)])
        d.clk.value = 1
        await Timer(5, units='ns')
        return writes, stores

    for run in range(2):
        d.rst.value = 1
        await edge(); await edge()
        assert int(d.wb_wen.value) == int(d.scalar_wen.value) == 0
        d.rst.value = 0
        writes, stores = [], []
        for cycle in range(1000):
            w, s = await edge()
            writes += w; stores += s
            if int(d.halted.value):
                break
        else:
            assert False, 'Program did not halt'
        halt_cycles = {'scalar_smoke': 31, 'scalar_control': 164}
        if program.stem in halt_cycles:
            assert cycle + 1 == halt_cycles[program.stem], (program.stem, cycle + 1)
        assert int(d.fault.value) == expected['fault'], (cycle, int(d.fault_pc.value))
        assert int(d.fault_pc.value) == expected['labels'][expected['fault_label']]
        assert writes == expected['writes'], (writes, expected['writes'])
        assert stores == expected['stores'], (stores, expected['stores'])
        for _ in range(12):
            w, s = await edge()
            assert not w and not s, 'Post-halt side effect'
            assert int(d.halted.value) == 1
        d._log.info('run %d: halted after %d cycles, writes=%s, stores=%s', run, cycle+1, writes, stores)
