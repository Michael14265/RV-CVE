PYTHON ?= .venv/bin/python

.PHONY: test test-rtl test-mapped test-density synth

test: test-fetch test-decode test-alu test-execute test-scalar-core test-rtl test-mapped test-density

test-rtl:
	$(PYTHON) scripts/sim.py memory
	$(PYTHON) scripts/sim.py lane
	$(PYTHON) scripts/sim.py scratchpad --lanes 1
	$(PYTHON) scripts/sim.py scratchpad --lanes 2
	$(PYTHON) scripts/sim.py scratchpad --lanes 8
	$(PYTHON) scripts/sim.py scratchpad --lanes 16
	$(PYTHON) scripts/sim.py scratchpad

synth:
	$(PYTHON) scripts/synth.py

test-mapped: synth
	$(PYTHON) scripts/sim.py mapped --lanes 1
	$(PYTHON) scripts/sim.py mapped --lanes 2
	$(PYTHON) scripts/sim.py mapped --lanes 8
	$(PYTHON) scripts/sim.py mapped --lanes 16
	$(PYTHON) scripts/sim.py mapped

test-density: synth
	$(PYTHON) scripts/sim.py density
	$(PYTHON) scripts/sim.py density-mapped

# Override VIVADO if the executable is not on PATH.
VIVADO ?= vivado
PART ?= xczu2eg-sfvc784-1-e
CLOCK_PERIOD ?= 10

.PHONY: test-alu synth-alu
test-alu:
	$(PYTHON) scripts/test_alu.py

synth-alu:
	mkdir -p build/synth/alu
	$(VIVADO) -mode batch -nojournal -log build/synth/alu/vivado.log -source scripts/synth_resources.tcl -tclargs -top alu -part $(PART) -combinational 1 -out build/synth/alu -bram_count 0 -require_no_dsp 1 -- rtl/alu.sv

.PHONY: test-fetch synth-fetch
test-fetch:
	$(PYTHON) scripts/test_fetch.py

synth-fetch:
	mkdir -p build/synth/fetch
	$(VIVADO) -mode batch -nojournal -log build/synth/fetch/vivado.log -source scripts/synth_resources.tcl -tclargs -top fetch -part $(PART) -period $(CLOCK_PERIOD) -out build/synth/fetch -generic "PROGRAM_FILE=$(CURDIR)/programs/fetch.hex" -require_bram 1 -bram_count 1 -require_no_dsp 1 -- rtl/fetch.sv rtl/imem.sv

.PHONY: test-decode
test-decode:
	$(PYTHON) scripts/test_decode.py

.PHONY: synth-decode
synth-decode:
	mkdir -p build/synth/decode
	$(VIVADO) -mode batch -nojournal -log build/synth/decode/vivado.log -source scripts/synth_resources.tcl -tclargs -top decode -part $(PART) -period $(CLOCK_PERIOD) -out build/synth/decode -bram_count 2 -require_no_dsp 1 -- rtl/main_decoder.sv rtl/register_file.sv rtl/decode.sv

.PHONY: test-execute synth-execute
test-execute:
	$(PYTHON) scripts/test_execute.py

synth-execute:
	mkdir -p build/synth/execute
	$(VIVADO) -mode batch -nojournal -log build/synth/execute/vivado.log -source scripts/synth_resources.tcl -tclargs -top execute -part $(PART) -period $(CLOCK_PERIOD) -out build/synth/execute -bram_count 0 -require_no_dsp 1 -- rtl/alu.sv rtl/execute.sv

.PHONY: scalar-programs test-scalar-core synth-scalar-core
scalar-programs:
	$(PYTHON) scripts/build_scalar_programs.py

test-scalar-core: scalar-programs
	$(PYTHON) scripts/test_scalar_core.py

synth-scalar-core: scalar-programs
	mkdir -p build/synth/scalar_core_v1
	$(VIVADO) -mode batch -nojournal -log build/synth/scalar_core_v1/vivado.log -source scripts/synth_resources.tcl -tclargs -top scalar_core_v1 -part $(PART) -period $(CLOCK_PERIOD) -out build/synth/scalar_core_v1 -generic "PROGRAM_FILE=$(CURDIR)/programs/scalar_smoke.hex" -bram_count 11 -dsp_count 4 -- rtl/scalar_core_v1.sv rtl/fetch.sv rtl/imem.sv rtl/decode.sv rtl/main_decoder.sv rtl/register_file.sv rtl/execute.sv rtl/alu.sv rtl/vector_mem.sv rtl/lane.sv rtl/replicated_bram.sv
