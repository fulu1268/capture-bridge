set ::verification_dir [file dirname [file normalize [info script]]]
set report [open [file join $::verification_dir placement.txt] w]
if {[catch {
    if {![IsSchematicViewActive]} {error "No active schematic page"}
    set session $::DboSession_s_pDboSession
    DboSession -this $session
    set design [$session GetActiveDesign]
    if {$design eq "NULL"} {error "No active design"}
    set status [DboState]
    set schematic [$design GetSchematic [DboTclHelper_sMakeCString SCHEMATIC1] $status]
    set page [$schematic GetPage [DboTclHelper_sMakeCString PAGE1] $status]
    set iter [$page NewPartInstsIter $status]
    set existing [$iter NextPartInst $status]
    delete_DboPagePartInstsIter $iter
    if {$existing ne "NULL"} {error "Placement requires an empty page"}
    PlacePart 2.0 2.0 {C:/Cadence/SPB_17.2/tools/capture/library/pspice/analog.olb} R {} FALSE
    PlacePart 4.0 2.0 {C:/Cadence/SPB_17.2/tools/capture/library/pspice/analog.olb} R {} FALSE
    source [file join $::verification_dir inspect.tcl]
    puts $report [inspect_page $page]
} message]} {
    puts $report "ERROR: $message\n$::errorInfo"
}
close $report
puts "Placement inspection written"
