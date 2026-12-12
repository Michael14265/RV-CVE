#!/usr/bin/env python3
"""Synthesize a top from rtl/ and write Vivado reports."""
import argparse
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PART = "xc7z007sclg400-1"
PROGRAMS = {
    "vector_processor": "vector_smoke.hex",
    "fetch": "fetch.hex",
    "imem": "fetch.hex",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("top", help="RTL module name")
    clock = parser.add_mutually_exclusive_group()
    clock.add_argument("--clock-mhz", type=float, help="target frequency (default: 100 MHz)")
    clock.add_argument("--period-ns", type=float, help="target period in nanoseconds")
    clock.add_argument("--combinational", action="store_true", help="resource reports without timing")
    parser.add_argument("--clock-port", help="clock input name (default: clk)")
    parser.add_argument("--part", default=DEFAULT_PART)
    parser.add_argument("--vivado", default="vivado", help="Vivado executable name or path")
    parser.add_argument("--threads", type=int, choices=range(1, 9), metavar="N",
                        help="Vivado thread limit from 1 to 8 (vector_processor defaults to 1)")
    parser.add_argument("--program", type=Path, help="override the ROM image for vector_processor, fetch, or imem")
    parser.add_argument("--lanes", type=int, help="override LANECOUNT")
    parser.add_argument("--input-width", type=int, help="adder tree input or processor MACC width")
    parser.add_argument("--bram-count", type=int, help="assert this many BRAM primitives")
    parser.add_argument("--dsp-count", type=int, help="assert this many DSP blocks")
    args = parser.parse_args()

    sources = sorted((ROOT / "rtl").rglob("*.sv"))
    module = re.compile(r"(?m)^\s*module\s+" + re.escape(args.top) + r"(?=\s|[\x28#;])")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", args.top) or not any(
        module.search(re.sub(r"/\*.*?\*/|//[^\n]*", "", source.read_text(), flags=re.S))
        for source in sources
    ):
        parser.error(f"unknown RTL top: {args.top}")

    if args.combinational and args.clock_port is not None:
        parser.error("--clock-port cannot be used with --combinational")
    if args.clock_port is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", args.clock_port):
        parser.error("--clock-port must be an RTL identifier")
    for value in (args.clock_mhz, args.period_ns):
        if value is not None and (not math.isfinite(value) or value <= 0):
            parser.error("clock frequency and period must be positive and finite")
    period = args.period_ns if args.period_ns is not None else 1000 / (args.clock_mhz or 100)
    if not math.isfinite(period):
        parser.error("requested frequency produces an invalid clock period")

    options = []
    if args.lanes is not None:
        if args.top not in ("vector_processor", "vector_dispatch", "vector_scratchpad", "adder_tree"):
            parser.error("--lanes requires a top with a LANECOUNT parameter")
        if args.lanes < 1 or args.lanes & (args.lanes - 1):
            parser.error("--lanes must be a positive power of two")
        options += ["-generic", f"LANECOUNT={args.lanes}"]
    if args.input_width is not None:
        if args.top not in ("adder_tree", "vector_processor", "vector_scratchpad"):
            parser.error("--input-width requires an adder tree or a top containing one")
        if args.input_width + (args.lanes or 4).bit_length() - 1 < 32 or args.input_width < 1:
            parser.error("the full sum must have at least 32 bits")
        if args.top != "adder_tree" and args.input_width > 48:
            parser.error("DSP partial sums are at most 48 bits")
        parameter = "INPUT_WIDTH" if args.top == "adder_tree" else "MACC_WIDTH"
        options += ["-generic", f"{parameter}={args.input_width}"]
    if args.threads is not None:
        options += ["-threads", str(args.threads)]
    if args.program is not None and args.top not in PROGRAMS:
        parser.error("--program is supported for vector_processor, fetch, and imem")
    if args.top in PROGRAMS:
        program = args.program or ROOT / "programs" / PROGRAMS[args.top]
        if not program.is_file():
            parser.error(f"ROM image does not exist: {program}")
        options += ["-generic", f"PROGRAM_FILE={program.resolve()}"]
    for name, count in (("bram", args.bram_count), ("dsp", args.dsp_count)):
        if count is not None:
            if count < 0:
                parser.error(f"--{name}-count must be nonnegative")
            options += [f"-{name}_count", str(count)]

    vivado = shutil.which(args.vivado)
    if vivado is None:
        parser.error(f"Vivado executable not found: {args.vivado}. Set PATH or use --vivado.")
    directory = ROOT / "scripts/output/synth" / args.top
    directory.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="run-", dir=directory))
    print(f"Vivado output: {out}", flush=True)
    command = [
        str(Path(vivado).absolute()), "-mode", "batch", "-nojournal", "-log", str(out / "vivado.log"),
        "-source", str(ROOT / "scripts/synth_resources.tcl"), "-tclargs",
        "-top", args.top, "-part", args.part, "-period", str(period),
        "-clock_port", args.clock_port or "clk", "-combinational", str(int(args.combinational)),
        "-out", str(out), *options, "--", *map(str, sources),
    ]
    try:
        subprocess.run(command, cwd=out, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Vivado failed ({error.__class__.__name__}). See {out / 'vivado.log'}\n")
    print(f"Reports: {out}", flush=True)


if __name__ == "__main__":
    main()
