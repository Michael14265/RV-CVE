#!/usr/bin/env python3
"""Check fixed and FIR-specialized reduction widths, including the bypass."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
for lanes, width in [(1, 36), (2, 36), (4, 36), (8, 36), (16, 36), (8, 35), (16, 34)]:
    build = root / 'build/sim' / f'tree_{lanes}_{width}'
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / 'rtl/adder_tree.sv'], hdl_toplevel='adder_tree',
                 parameters={'LANECOUNT': lanes, 'INPUT_WIDTH': width},
                 build_dir=build, timescale=('1ns', '1ps'), always=True)
    runner.test(hdl_toplevel='adder_tree', test_module='test_adder_tree',
                build_dir=build, results_xml='results.xml',
                extra_env={'LANECOUNT': str(lanes), 'INPUT_WIDTH': str(width)})
    count, failures = get_results(build / 'results.xml')
    if failures or not count:
        raise SystemExit(f'{lanes} x {width}: {failures} failures / {count} tests')
