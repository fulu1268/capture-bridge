# Throwaway connectivity spike. Load with source from Capture's Command Window.
# Only a fixed, read-only health request is accepted.
namespace eval ::orcad_spike {
    variable listener
}
proc ::orcad_spike::receive {channel} {
    if {[eof $channel]} {close $channel; return}
    if {[gets $channel request] < 0} {return}
    if {$request eq "PING"} {
        set available 0
        if {[info exists ::DboSession_s_pDboSession]} {
            set available [expr {$::DboSession_s_pDboSession ne "NULL"}]
        }
        puts $channel "OK|[info patchlevel]|$available"
    } else {
        puts $channel "ERROR|unsupported request"
    }
    close $channel
}
proc ::orcad_spike::accept {channel address port} {
    fconfigure $channel -blocking 0 -buffering line -translation lf
    fileevent $channel readable [list ::orcad_spike::receive $channel]
    after 5000 [list catch [list close $channel]]
}
if {![info exists ::orcad_spike::listener]} {
    set ::orcad_spike::listener [socket -server ::orcad_spike::accept -myaddr 127.0.0.1 47821]
}
puts "OrCAD experiment listening on 127.0.0.1:47821"
