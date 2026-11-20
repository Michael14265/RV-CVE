#!/usr/bin/env python3
"""Synthesize UltraScale+ datapaths and fail on incorrect primitive mapping."""
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_mapping(path, top, lanes):
    modules = json.loads(path.read_text())["modules"]
    cells = modules[top]["cells"]
    counts = Counter(cell["type"] for cell in cells.values())
    require(counts["RAMB18E2"] == 2 * lanes, f"wrong BRAM count: {counts}")
    require(counts["DSP48E2"] == lanes, f"wrong DSP count: {counts}")
    allowed = re.compile(r"^(RAMB18E2|DSP48E2|LUT[1-6]|MUXF[789]|FDRE|FDSE|FDCE|FDPE|BUFG|INV)$")
    require(all(allowed.fullmatch(t) for t in counts), f"unexpected cells: {counts}")
    for name, cell in cells.items():
        kind = cell["type"]
        require(kind in modules, f"unresolved cell {name}: {kind}")
        parameters = cell["parameters"]
        expected = {}
        strings = {}
        if kind == "RAMB18E2":
            expected = dict(READ_WIDTH_A=36, READ_WIDTH_B=0, WRITE_WIDTH_A=0,
                            WRITE_WIDTH_B=36, DOA_REG=0, DOB_REG=0)
            strings = dict(CLOCK_DOMAINS="COMMON", WRITE_MODE_A="READ_FIRST", WRITE_MODE_B="READ_FIRST")
        elif kind == "DSP48E2":
            expected = dict(AREG=2, BREG=2, ACASCREG=2, BCASCREG=2, MREG=1, PREG=1,
                            ADREG=0, DREG=0, CREG=0, ALUMODEREG=0, OPMODEREG=0,
                            INMODEREG=0, CARRYINREG=0, CARRYINSELREG=0)
            strings = dict(USE_MULT="MULTIPLY", USE_SIMD="ONE48", AMULTSEL="A", BMULTSEL="B",
                           A_INPUT="DIRECT", B_INPUT="DIRECT")
        for key, value in expected.items():
            require(key in parameters and int(parameters[key], 2) == value,
                    f"{name}: incorrect {key}")
        for key, value in strings.items():
            require(parameters.get(key) == value, f"{name}: incorrect {key}")
    return dict(
        lanes=lanes, LUT=sum(n for t, n in counts.items() if re.fullmatch(r"LUT[1-6]", t)),
        FF=sum(n for t, n in counts.items() if t.startswith("FD")),
        RAMB18E2=counts["RAMB18E2"], DSP48E2=counts["DSP48E2"], cells=dict(sorted(counts.items()))
    )


def main():
    results = {}
    for name, top, lanes in [("lane", "lane", 1)] + [(f"scratchpad_{n}", "vector_scratchpad", n) for n in (1, 2, 4, 8, 16)]:
        out = ROOT / "build/synth" / name
        out.mkdir(parents=True, exist_ok=True)
        # Relative paths keep the generated script runnable from the repo root.
        rel = out.relative_to(ROOT)
        script = "read_verilog -sv rtl/replicated_bram.sv rtl/lane.sv rtl/vector_mem.sv\n"
        if top == "vector_scratchpad":
            script += f"chparam -set LANECOUNT {lanes} {top}\n"
        script += f"synth_xilinx -family xcup -top {top} -flatten -noiopad\n"
        script += "check -assert\n"
        script += f"write_json {rel}/mapped.json\nwrite_verilog -noattr {rel}/mapped.v\n"
        (out / "synth.ys").write_text(script)
        subprocess.run(["yosys", "-Q", "-T", "-l", str(out / "yosys.log"), "-s", str(out / "synth.ys")],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        results[name] = check_mapping(out / "mapped.json", top, lanes)
        (out / "resources.json").write_text(json.dumps(results[name], indent=2) + "\n")
        print(name, results[name], flush=True)
    (ROOT / "build/synth/summary.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
