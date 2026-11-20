#!/usr/bin/env python3
"""Run combinational ALU tests and registered decoder integration tests."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
for top, module, sources in [
    ('alu', 'test_alu', ['rtl/alu.sv']),
    ('decoder_alu', 'test_decoder_alu',
     ['rtl/alu.sv', 'rtl/main_decoder.sv', 'tests/decoder_alu.sv']),
]:
    build = root / 'build/sim' / top
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / name for name in sources],
                 hdl_toplevel=top, build_dir=build,
                 timescale=('1ns', '1ps'), always=True)
    runner.test(hdl_toplevel=top, test_module=module, build_dir=build,
                results_xml='results.xml')
    count, failures = get_results(build / 'results.xml')
    if failures or not count:
        raise SystemExit(f'{top}: {failures} failures / {count} tests')
