#!/usr/bin/env python3
"""Check execute registers and alignment with the real decoder/register file."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
for top, sources in [
    ('execute', ['rtl/alu.sv', 'rtl/execute.sv']),
    ('decode_execute', ['rtl/alu.sv', 'rtl/execute.sv', 'rtl/main_decoder.sv',
                        'rtl/register_file.sv', 'rtl/decode.sv', 'tests/decode_execute.sv']),
]:
    build = root / 'build/sim' / top
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / name for name in sources],
                 hdl_toplevel=top, build_dir=build,
                 timescale=('1ns', '1ps'), always=True)
    runner.test(hdl_toplevel=top, test_module='test_' + top,
                build_dir=build, results_xml='results.xml')
    count, failures = get_results(build / 'results.xml')
    if failures or not count:
        raise SystemExit(f'{top}: {failures} failures / {count} tests')
