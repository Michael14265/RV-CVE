"""Locate the AMD simulation models used by both processor and lane tests."""
import os
from pathlib import Path
import shutil


def verilog_dir():
    if os.environ.get('XILINX_VERILOG'):
        return Path(os.environ['XILINX_VERILOG'])
    vivado = shutil.which('vivado')
    if vivado:
        models = Path(vivado).resolve().parents[1] / 'data/verilog/src'
        if (models / 'glbl.v').exists():
            return models
    return Path('/opt/Vivado/2025.1/2025.1/data/verilog/src')
