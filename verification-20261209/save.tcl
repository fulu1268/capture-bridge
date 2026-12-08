set report [open [file join $::verification_dir saved.txt] w]
if {[catch {
    source [file join $::verification_dir inspect.tcl]
    puts $report [inspect_page $page]
    set save_status [$session SaveDesign $design]
    if {[$save_status Failed]} {error "SaveDesign failed"}
    puts $report "SAVED"
} message]} {puts $report "ERROR: $message\n$::errorInfo"}
close $report
puts "Save inspection written"
