#!/usr/bin/env python3
"""Run the portable fetch RTL against a cycle-accurate cocotb scoreboard."""
from pathlib import Path
import sys
from cocotb.runner import get_runner, get_results

root = Path(__file__).resolve().parents[1]
build = root / "build/sim/fetch"
runner = get_runner("icarus")
runner.build(
    verilog_sources=[root / "rtl/fetch.sv", root / "rtl/imem.sv"],
    hdl_toplevel="fetch",
    parameters={"PROGRAM_FILE": '"' + str(root / "programs/fetch.hex") + '"'},
    build_dir=build, timescale=("1ns", "1ps"), always=True,
)
sys.path.insert(0, str(root / "tests"))
runner.test(hdl_toplevel="fetch", test_module="test_fetch", build_dir=build,
            extra_env={"PROGRAM_FILE": str(root / "programs/fetch.hex")},
            results_xml="results.xml")
count, failures = get_results(build / "results.xml")
if failures or not count:
    raise SystemExit(f"{failures} failures / {count} tests")
