# Vector Dispath Unit Micro-arch Plan

## IO
Inputs: 
* funct3 code (vector main op type)
* funct7 code (vector alu op type)
* valid instr
* immediate (low 17ish bits)
* rs1/rs2/rs3

Outputs: 
* vector_op_active (use to select correct inputs to FUs)
* busy (==RUNNING)
* wen * lane_count
* waddr(shortened, don't need bank sel since addresses will bypass bank sel mux) * lane_count
* raddr (same ^) * lane_count
* alu_op_code
* srcA scalar
* vv vs vx enable signal (use scalar as ALU a input)

## Logic

Idle State: 
if(valid instr)
case(funct3)

vec_len_op: vec_len reg = immediate
next_state = Idle

else: next_state = Running
dsp_op_code set based on case(funct7 code)
set dsp_slice_opcode_mux select signal to accept above value
register rs1-rs3 in opA,opB,opC

Running State:
(I think simplest method potentially is single counter, hardcoded for pipeline latency + vec length, then issue certain signals based on counter value) (or sep states for each)
i.e
1: issue initial reads, opcode is set
2: After delay based on difference in latency between read issue + dsp slice output data reaching writeback stage and the waddr/wen reaching writeback stage, start issuing w enables and addresses. 

For above logic, if we have a .vx instruction, set those signals correctly in the idle state, and then don't increment srcA reg during dispatch. For address signals, when they're dispatched, increment every cycle

## Function with Interleaving Banked Memory
Assume vector length non zero, and multiple of lane count. 
Then on each vector operation, we'll be bypassing the mux sel, so we 
still increment each addr by one per cycle, but from an architectural
perspective, after the warm up (this whole structure should be 
pipelined) we'll by commiting results lane_count at a time to memory.
Each bank will get the same address base per write, and since the
banking is interleaved, this will result in "accesses" to [base],
[base + 1], [base + 2], ..., [base + lane_count - 1]. We'll prob
need to do something like when the register base addresses arrive, we
slice a few lsb off, since those are usually bank select bits in an
interleaved banking memory scheme. 

Assume disjoint reads / writes (programmer's responsibility)

