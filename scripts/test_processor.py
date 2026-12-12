#!/usr/bin/env python3
"""Run processor programs using AMD scratchpad/DSP simulation models."""
import argparse
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results
from primitive_models import verilog_dir
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
vendor = verilog_dir()
rtl = ['vector_processor', 'pipeline_control', 'vector_dispatch', 'fetch', 'imem', 'decode', 'main_decoder', 'register_file',
       'execute', 'alu', 'vector_mem', 'adder_tree', 'lane', 'replicated_bram']
parser = argparse.ArgumentParser()
group = parser.add_mutually_exclusive_group()
group.add_argument('--vector', action='store_true')
group.add_argument('--vmacc', action='store_true')
args = parser.parse_args()
programs = ['vector_smoke'] if args.vector else [
    'scalar_' + case for case in ('smoke', 'control', 'illegal', 'load_alignment', 'store_alignment',
                                  'data_range', 'target_alignment', 'target_range', 'fetch_range')]
module = 'test_vector_processor' if args.vector else 'test_scalar_core'
if args.vmacc:
    programs = ['fir64']
    module = 'test_vmacc'
for name in programs:
    build = root / 'build/sim' / name
    runner = get_runner('icarus')
    runner.build(verilog_sources=[root / f'rtl/{n}.sv' for n in rtl] +
                 [vendor/'glbl.v', vendor/'unisims/RAMB18E1.v', vendor/'unisims/DSP48E1.v'],
                 hdl_toplevel='vector_processor', build_dir=build,
                 parameters={'PROGRAM_FILE': '"' + str(root / f'programs/{name}.hex') + '"'},
                 build_args=['-s', 'glbl', '-y', str(vendor/'unisims')],
                 timescale=('1ns','1ps'), always=True)
    runner.test(hdl_toplevel='vector_processor', test_module=module,
                build_dir=build, results_xml='results.xml',
                extra_env={'PROGRAM_EXPECTED': str(root / f'programs/{name}.json')})
    count, failures = get_results(build/'results.xml')
    if failures or not count:
        raise SystemExit(f'{name}: {failures} failures / {count} tests')
