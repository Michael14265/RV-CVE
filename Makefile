PYTHON ?= .venv/bin/python

.PHONY: test test-rtl test-mapped test-density synth

test: test-fetch test-decode test-alu test-execute test-scalar-core test-vector test-adder-tree test-vmacc test-rtl test-mapped test-density

test-rtl:
	$(PYTHON) scripts/sim.py memory
	$(PYTHON) scripts/sim.py lane
	$(PYTHON) scripts/sim.py scratchpad --lanes 1
	$(PYTHON) scripts/sim.py scratchpad --lanes 2
	$(PYTHON) scripts/sim.py scratchpad --lanes 8
	$(PYTHON) scripts/sim.py scratchpad --lanes 16
	$(PYTHON) scripts/sim.py scratchpad

synth:
	$(PYTHON) scripts/synth_mapped.py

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
PART ?= xc7z007sclg400-1
CLOCK_PERIOD ?= 10
LANES ?= 4
MACC_WIDTH ?= 36

.PHONY: test-alu synth-alu
test-alu:
	$(PYTHON) scripts/test_alu.py

synth-alu:
	$(PYTHON) scripts/synth.py alu --vivado "$(VIVADO)" --part "$(PART)" --combinational --bram-count 0 --dsp-count 0

.PHONY: test-fetch synth-fetch
test-fetch:
	$(PYTHON) scripts/test_fetch.py

synth-fetch:
	$(PYTHON) scripts/synth.py fetch --vivado "$(VIVADO)" --part "$(PART)" --period-ns "$(CLOCK_PERIOD)" --bram-count 1 --dsp-count 0

.PHONY: test-decode
test-decode:
	$(PYTHON) scripts/test_decode.py

.PHONY: synth-decode
synth-decode:
	$(PYTHON) scripts/synth.py decode --vivado "$(VIVADO)" --part "$(PART)" --period-ns "$(CLOCK_PERIOD)" --bram-count 3 --dsp-count 0

.PHONY: test-execute synth-execute
test-execute:
	$(PYTHON) scripts/test_execute.py

synth-execute:
	$(PYTHON) scripts/synth.py execute --vivado "$(VIVADO)" --part "$(PART)" --period-ns "$(CLOCK_PERIOD)" --bram-count 0 --dsp-count 0

.PHONY: scalar-programs test-scalar-core synth-scalar-core
scalar-programs:
	$(PYTHON) scripts/build_scalar_programs.py

test-scalar-core: scalar-programs
	$(PYTHON) scripts/test_processor.py

.PHONY: vector-programs test-vector synth-vector-processor
vector-programs:
	$(PYTHON) scripts/build_vector_program.py

test-vector: vector-programs
	$(PYTHON) scripts/test_dispatch.py
	$(PYTHON) scripts/test_processor.py --vector

synth-scalar-core: synth-vector-processor
synth-vector-processor: vector-programs
	$(PYTHON) scripts/synth.py vector_processor --vivado "$(VIVADO)" --part "$(PART)" \
		--period-ns "$(CLOCK_PERIOD)" --lanes $(LANES) --input-width $(MACC_WIDTH) \
		--bram-count $$((4 + 2 * $(LANES))) --dsp-count $(LANES) $(if $(SYNTH_THREADS),--threads "$(SYNTH_THREADS)")

.PHONY: test-adder-tree synth-adder-tree
test-adder-tree:
	$(PYTHON) scripts/test_adder_tree.py

synth-adder-tree:
	@set -e; for config in 4:36 8:36 16:36 8:35 16:34; do \
		echo "Adder tree lanes:width $$config"; \
		$(PYTHON) scripts/synth.py adder_tree --vivado "$(VIVADO)" --part "$(PART)" \
			--period-ns "$(CLOCK_PERIOD)" --lanes "$${config%:*}" --input-width "$${config#*:}" \
			--bram-count 0 --dsp-count 0; \
	done

.PHONY: fir-program test-vmacc
fir-program:
	$(PYTHON) scripts/build_fir_program.py

test-vmacc: fir-program
	$(PYTHON) scripts/test_processor.py --vmacc
