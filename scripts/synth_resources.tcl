# Vivado backend for scripts/synth.py.
array set opt {-top {} -part xc7z007sclg400-1 -period 10 -clock_port clk -out build/synth/resources -require_bram 0 -require_no_dsp 0 -bram_count -1 -combinational 0 -dsp_count -1 -threads {}}
set generics {}
set sources {}
for {set i 0} {$i < [llength $argv]} {incr i} {
    set key [lindex $argv $i]
    if {$key eq "--"} {
        set sources [lrange $argv [expr {$i + 1}] end]
        break
    }
    if {$key ne "-generic" && ![info exists opt($key)]} {error "Unknown option: $key"}
    incr i
    if {$i >= [llength $argv]} {error "Missing value for $key"}
    set value [lindex $argv $i]
    if {$key eq "-generic"} {lappend generics $value} else {set opt($key) $value}
}
if {$opt(-top) eq "" || [llength $sources] == 0} {error "Specify -top MODULE and -- RTL_FILES"}
if {![string is double -strict $opt(-period)] || $opt(-period) <= 0} {error "Clock period must be positive"}
if {$opt(-threads) eq "" && $opt(-top) eq "vector_processor"} {set opt(-threads) 1}
if {$opt(-threads) ne ""} {
    if {![string is integer -strict $opt(-threads)] || $opt(-threads) < 1 || $opt(-threads) > 8} {
        error "Thread limit must be an integer from 1 to 8"
    }
    set_param general.maxThreads $opt(-threads)
    puts "Vivado thread limit: [get_param general.maxThreads]"
}
set out [file normalize $opt(-out)]
file mkdir $out
create_project -in_memory -part $opt(-part)
foreach source $sources {
    if {![file isfile $source]} {error "Missing RTL source: $source"}
    read_verilog -sv [file normalize $source]
}
if {!$opt(-combinational)} {
    set fp [open $out/clock.xdc w]
    puts $fp [format {create_clock -name %s -period %s [get_ports %s]} [list $opt(-clock_port)] $opt(-period) [list $opt(-clock_port)]]
    close $fp
    read_xdc $out/clock.xdc
}
set args [list -top $opt(-top) -part $opt(-part) -mode out_of_context]
# The RTL defaults to 7-series primitives. Preserve the UltraScale(+) override.
if {[regexp {^xc(zu|ku|vu|au)} $opt(-part)]} {lappend args -verilog_define ULTRASCALE}
if {[llength $generics]} {lappend args -generic $generics}
synth_design {*}$args
if {!$opt(-combinational) && ![llength [get_ports -quiet $opt(-clock_port)]]} {error "Top must expose a clock port named $opt(-clock_port)"}
report_utilization -file $out/utilization.rpt
report_utilization -hierarchical -file $out/utilization_hierarchical.rpt
if {!$opt(-combinational)} {
    report_timing_summary -file $out/timing_summary.rpt
    report_timing -max_paths 20 -file $out/register_paths.rpt
    # Report the local forwarding paths when a register file is present.
    set bypass_regs [get_cells -quiet -hierarchical -filter {NAME =~ *bypass*reg* || NAME =~ *forward_data*reg*}]
    if {[llength $bypass_regs]} {
        report_timing -from $bypass_regs -max_paths 10 -file $out/bypass_paths.rpt
    }
}
write_checkpoint -force $out/synth.dcp
set counts [dict create LUT 0 FF 0 CARRY 0 DSP 0 RAMB18 0 RAMB36 0]
foreach cell [get_cells -hierarchical] {
    set ref [get_property REF_NAME $cell]
    foreach {kind pattern} {LUT {^LUT[1-6]} FF {^FD} CARRY {^CARRY} DSP {^DSP(48|58)} RAMB18 {^RAMB18} RAMB36 {^RAMB36}} {
        if {[regexp $pattern $ref]} {dict incr counts $kind}
    }
}
# Primitive cells can share a physical LUT; use the utilization count.
dict set counts LUT_CELLS [dict get $counts LUT]
set fp [open $out/utilization.rpt r]
set utilization [read $fp]
close $fp
if {![regexp {\|[ 	]*(CLB|Slice) LUTs\*?[ 	]*\|[ 	]*([0-9]+)} $utilization match family physical_luts]} {
    error "Cannot read physical LUT count from utilization report"
}
dict set counts LUT $physical_luts
set fp [open $out/resources.txt w]
if {$opt(-combinational)} {
    puts $fp "top=$opt(-top) part=$opt(-part) timing=unconstrained_combinational"
} else {
    puts $fp "top=$opt(-top) part=$opt(-part) clock_period_ns=$opt(-period)"
}
dict for {kind count} $counts {puts $fp "$kind=$count"}
close $fp
puts "RESOURCE_COUNTS $counts"
if {$opt(-require_bram) && [dict get $counts RAMB18] + [dict get $counts RAMB36] == 0} {
    error "Expected inferred BRAM, but synthesis produced none"
}
if {$opt(-require_no_dsp) && [dict get $counts DSP] != 0} {error "Unexpected DSP usage"}

if {$opt(-bram_count) >= 0 && [dict get $counts RAMB18] + [dict get $counts RAMB36] != $opt(-bram_count)} {
    error "Unexpected number of BRAM primitives (expected $opt(-bram_count))"
}

# DSP48E2 may expose internal DSP_* subcells; count the physical block only.
if {$opt(-dsp_count) >= 0 && [dict get $counts DSP] != $opt(-dsp_count)} {
    error "Unexpected number of DSP blocks (expected $opt(-dsp_count))"
}
