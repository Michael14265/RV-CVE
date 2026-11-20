#!/usr/bin/env python3
"""Run complete scalar programs using AMD scratchpad/DSP simulation models."""
import os
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
vendor = Path(os.environ.get('XILINX_VERILOG', '/opt/Vivado/2025.1/2025.1/data/verilog/src'))
rtl = ['scalar_core_v1', 'fetch', 'imem', 'decode', 'main_decoder', 'register_file',
       'execute', 'alu', 'vector_mem', 'lane', 'replicated_bram']
for program in ['smoke', 'control', 'illegal', 'load_alignment', 'store_alignment',
                'data_range', 'target_alignment', 'target_range', 'fetch_range']:
    name = 'scalar_' + program
    build = root / 'build/sim' / name
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / f'rtl/{n}.sv' for n in rtl] +
                 [vendor/'glbl.v', vendor/'unisims/RAMB18E2.v', vendor/'unisims/DSP48E2.v'],
                 hdl_toplevel='scalar_core_v1', build_dir=build,
                 parameters={'PROGRAM_FILE': '"' + str(root / f'programs/{name}.hex') + '"'},
                 build_args=['-s', 'glbl', '-y', str(vendor/'unisims')],
                 timescale=('1ns','1ps'), always=True)
    runner.test(hdl_toplevel='scalar_core_v1', test_module='test_scalar_core',
                build_dir=build, results_xml='results.xml',
                extra_env={'PROGRAM_EXPECTED': str(root / f'programs/{name}.json')})
    count, failures = get_results(build/'results.xml')
    if failures or not count:
        raise SystemExit(f'{name}: {failures} failures / {count} tests')
