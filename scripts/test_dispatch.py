#!/usr/bin/env python3
"""Check dispatch row conversion and timing at every supported test width."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
for lanes in (1, 2, 4, 8, 16):
    build = root / 'build/sim' / f'dispatch_{lanes}'
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / 'rtl/vector_dispatch.sv'],
                 hdl_toplevel='vector_dispatch', parameters={'LANECOUNT': lanes},
                 build_dir=build, timescale=('1ns', '1ps'), always=True)
    runner.test(hdl_toplevel='vector_dispatch', test_module='test_dispatch',
                build_dir=build, results_xml='results.xml', extra_env={'LANECOUNT': str(lanes)})
    count, failures = get_results(build / 'results.xml')
    if failures or not count:
        raise SystemExit(f'{lanes} lanes: {failures} failures / {count} tests')
