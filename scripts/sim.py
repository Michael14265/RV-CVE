#!/usr/bin/env python3
"""Run cocotb against actual AMD primitive models, including a mapped netlist."""
import argparse
from pathlib import Path
import sys
from cocotb.runner import get_runner
from primitive_models import verilog_dir

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("target", choices=["memory", "lane", "scratchpad", "mapped", "density", "density-mapped"])
parser.add_argument("--lanes", type=int, default=4)
parser.add_argument("--vcd", action="store_true", help="write wave.vcd with interface and lane datapath signals")
args = parser.parse_args()
if args.lanes < 1 or args.lanes & (args.lanes - 1):
    parser.error("lane count must be a positive power of two")
vendor = verilog_dir()
rtl = [ROOT / "rtl/adder_tree.sv", ROOT / "rtl/replicated_bram.sv", ROOT / "rtl/lane.sv", ROOT / "rtl/vector_mem.sv"]
top = {"memory": "replicated_bram", "lane": "lane"}.get(args.target, "vector_scratchpad")
module = {"mapped": "test_scratchpad", "density-mapped": "test_density"}.get(args.target, "test_" + args.target)
if args.target in ("mapped", "density-mapped"):
    rtl = [ROOT / f"build/synth/scratchpad_{args.lanes}/mapped.v"]
    if not rtl[0].exists():
        parser.error("mapped netlist missing; run scripts/synth_mapped.py first")
sources = rtl + [vendor / "glbl.v", vendor / "unisims/RAMB18E1.v", vendor / "unisims/DSP48E1.v"]
for path in sources:
    if not path.is_file():
        parser.error(f"missing source: {path}; set XILINX_VERILOG if needed")
build = ROOT / f"build/sim/{args.target}_{args.lanes}"
resources = ROOT / f"build/synth/scratchpad_{args.lanes}/resources.json"
if args.target.startswith("density") and not resources.is_file():
    parser.error("resource report missing; run scripts/synth_mapped.py first")
build_args = ["-s", "glbl", "-y", str(vendor / "unisims")]
if args.vcd:
    build.mkdir(parents=True, exist_ok=True)
    # A separate simulation root keeps all waveform machinery out of synthesis.
    # Dump the interfaces, not the vendor models' large internal state arrays.
    scopes = [top]
    if args.target in ("scratchpad", "density"):
        for bank in range(args.lanes):
            scopes += [f"{top}.banks[{bank}].unit", f"{top}.banks[{bank}].unit.memory"]
    elif args.target == "lane":
        scopes += ["lane.memory"]
    dump = build / "vcd_dump.sv"
    dump.write_text('module vcd_dump; initial begin\n  $dumpfile("wave.vcd");\n' +
                    "".join(f"  $dumpvars(1, {scope});\n" for scope in scopes) +
                    "end endmodule\n")
    sources.append(dump)
    build_args += ["-s", "vcd_dump"]
runner = get_runner("icarus")
runner.build(
    verilog_sources=sources, hdl_toplevel=top,
    parameters={"LANECOUNT": args.lanes} if args.target in ("scratchpad", "density") else {},
    build_args=build_args,
    build_dir=build, timescale=("1ns", "1ps"), always=True,
)
sys.path.insert(0, str(ROOT / "tests"))
runner.test(hdl_toplevel=top, test_module=module, build_dir=build,
            extra_env={"LANECOUNT": str(args.lanes), "RESOURCE_REPORT": str(resources), "SIM_TARGET": args.target}, results_xml="results.xml")
# runner.test does not raise on failed tests outside pytest in cocotb 1.x.
from cocotb.runner import get_results
num_tests, failures = get_results(build / "results.xml")
if failures or not num_tests:
    raise SystemExit(f"{failures} failures / {num_tests} tests")

if args.vcd:
    wave = build / "wave.vcd"
    if not wave.is_file() or wave.stat().st_size == 0:
        raise SystemExit("VCD output missing or empty")
    print(f"Waveform: {wave}")
