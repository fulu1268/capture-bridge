set report [open [file join $::verification_dir wired.txt] w]
if {[catch {
    if {![IsSchematicViewActive]} {error "Schematic page must be active"}
    PlaceWire 2.3 2.1 3.9 2.1
    PlaceNetAlias 3.0 2.1 MCP_TEST
    puts $report [inspect_page $page]
    flush $report
    DboSession_MarkAllLibForSave $session $design
    set save_status [$session SaveDesign $design]
    if {[DboState_Failed $save_status]} {error "SaveDesign failed"}
    puts $report "SAVED"
} message]} {puts $report "ERROR: $message\n$::errorInfo"}
close $report
puts "Wire and save inspection written"
