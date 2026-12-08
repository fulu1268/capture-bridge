set report [open [file join $::verification_dir named.txt] w]
if {[catch {
    set iter [$page NewPartInstsIter $status]
    set part [$iter NextPartInst $status]
    set index 0
    while {$part ne "NULL"} {
        incr index
        $part SetReference [DboTclHelper_sMakeCString R$index]
        set position [$part GetLocation $status]
        puts $report "R$index location [DboTclHelper_sGetCPointX $position] [DboTclHelper_sGetCPointY $position]"
        set part [$iter NextPartInst $status]
    }
    delete_DboPagePartInstsIter $iter
    source [file join $::verification_dir inspect.tcl]
    puts $report [inspect_page $page]
} message]} {puts $report "ERROR: $message\n$::errorInfo"}
close $report
puts "Pin coordinates written"
