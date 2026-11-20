#!/usr/bin/env python3
"""Test the registered decoder and combinational immediate extender using Icarus/cocotb."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tests"))
for top, test in [("main_decoder", "test_main_decoder"), ("immediate_extend", "test_immediate"),
                  ("register_file", "test_register_file"), ("decode", "test_decode")]:
    build = root / "build/sim" / top
    runner = get_runner("icarus")
    runner.build(verilog_sources=[root / "rtl" / name for name in
                                  ["main_decoder.sv", "register_file.sv", "decode.sv"]], hdl_toplevel=top,
                 build_dir=build, timescale=("1ns", "1ps"), always=True)
    runner.test(hdl_toplevel=top, test_module=test, build_dir=build,
                results_xml="results.xml")
    count, failures = get_results(build / "results.xml")
    if failures or not count:
        raise SystemExit(f"{top}: {failures} failures / {count} tests")
