Design principle	Motivation
Maximize hard-resource utilization	Exploit DSP slices and BRAM rather than recreating their functionality in LUTs.
Minimize control overhead	Make replication of many cores economically viable.
Preserve scalar programmability	Leverage existing RISC-V compiler infrastructure for sequential code.
Minimize unnecessary data movement	Avoid redundant copies between scalar memory and vector register files.
Enable deterministic execution	Facilitate real-time DSP processing and performance analysis.
Enable architectural specialization	Avoid spending resources on functionality that an application doesn't require.
Maintain modularity and verifiability	Allow individual subsystems to be independently tested, proven and replaced.