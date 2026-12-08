set ::verification_dir [file dirname [file normalize [info script]]]
set report [open [file join $::verification_dir reopened.txt] w]
if {[catch {
    set session $::DboSession_s_pDboSession
    DboSession -this $session
    set status [DboState]
    set design [$session GetDesignAndSchematics [DboTclHelper_sMakeCString [file join $::verification_dir DESIGN1.DSN]] $status]
    if {$design eq "NULL"} {error "Cannot reopen saved design"}
    set schematic [$design GetSchematic [DboTclHelper_sMakeCString SCHEMATIC1] $status]
    if {$schematic eq "NULL"} {error "Missing schematic"}
    set page [$schematic GetPage [DboTclHelper_sMakeCString PAGE1] $status]
    if {$page eq "NULL"} {error "Missing page"}
    source [file join $::verification_dir inspect.tcl]
    set actual [inspect_page $page]
    puts $report $actual
    set expected "R1 1 190 210 UNCONNECTED\nR1 2 230 210 MCP_TEST\nR2 1 390 210 MCP_TEST\nR2 2 430 210 UNCONNECTED"
    if {$actual ne $expected} {error "Saved pin connectivity does not match expected"}
    set wires [$page NewWiresIter $status]
    set count 0
    set wire [$wires NextWire $status]
    while {$wire ne "NULL"} {
        incr count
        set wire [$wires NextWire $status]
    }
    delete_DboPageWiresIter $wires
    if {$count != 1} {error "Expected one wire, found $count"}
    puts $report "WIRE_COUNT $count\nPASS"
} message]} {puts $report "ERROR: $message\n$::errorInfo"}
close $report
puts "Reopened design inspection written"
