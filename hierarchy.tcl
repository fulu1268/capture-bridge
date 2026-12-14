# One native Capture schematic per top-level instance, connected by named ports.
namespace eval ::capture_bridge {variable children}

proc ::capture_bridge::child_schematic {d page st} {
    return [nonnull [$d GetSchematic [cs "SUB_[ident $page]"] $st]]
}
proc ::capture_bridge::save_children {name d st} {
    variable children
    if {![info exists children($name)]} {return}
    foreach page $children($name) {
        set sch [child_schematic $d $page $st]
        check [$sch SavePage [nonnull [$sch GetPage [cs $page] $st]]]
        check [$d SaveSchematic $sch]
    }
}
proc ::capture_bridge::port_symbol {d st} {
    set lib [nonnull [[session] GetLib [cs [dict get [libraries] capsym.olb]] $st]]
    set src [nonnull [$lib GetPortSymbol [cs PORTBOTH-L] $st]]
    $d CopySymbol $src [cs MCP_PORT] $st
    check $st
    set sym [nonnull [$d GetPortSymbol [cs MCP_PORT] $st]]
    check [$d SavePortSymbol $sym]
    return $sym
}
proc ::capture_bridge::place_block {rootPage page nets index st} {
    set x [expr {280+($index%4)*600}]
    set y [expr {180+($index/4)*620}]
    set box [DboTclHelper_sMakeCRect 0 0 260 [expr {40+30*[llength $nets]}]]
    set inst [nonnull [$rootPage NewDrawnInst $st [cs $page] $box [point $x $y]]]
    check [$inst SetReference [cs $page]]
    check [$inst SetIsPrimitiveProp $::DboValue_NOT_PRIMITIVE]
    check [$inst SetContentsViewType $::DboValue_SCHEMATIC_VIEW_TYPE]
    check [$inst SetContentsLibName [cs ""]]
    check [$inst SetContentsViewName [cs "SUB_$page"]]
    set row 30
    foreach net [lsort $nets] {
        set pin [nonnull [$inst NewPortInstScalar $st [cs $net] 1 [point 0 $row] [point -10 $row] 1]]
        set hot [$pin GetOffsetHotSpot $st]
        set tip [point [expr {[DboTclHelper_sGetCPointX $hot]-100}] [DboTclHelper_sGetCPointY $hot]]
        set wire [nonnull [$rootPage NewWireScalar $st $hot $tip]]
        nonnull [$wire NewAlias $st [cs $net] $tip [font] 0 48]
        check $st
        incr row 30
    }
}
proc ::capture_bridge::inspect_blocks {name d st} {
    variable children
    set root [page $d $st]
    set blocks {}
    set pageList {}
    set it [nonnull [$root NewPartInstsIter $st]]
    try {
        for {set inst [$it NextPartInst $st]} {$inst ne "NULL"} {set inst [$it NextPartInst $st]} {
            set text [cs ""]
            $inst GetReference $text
            set page [DboTclHelper_sGetConstCharPtr $text]
            if {$page ni $children($name)} {error "Unexpected root block $page"}
            set view [cs ""]
            $inst GetContentsViewName $view
            set pins {}
            set pit [nonnull [$inst NewPinsIter $st]]
            try {
                for {set pin [$pit NextPin $st]} {$pin ne "NULL"} {set pin [$pit NextPin $st]} {
                    set label [cs ""]
                    $pin GetPinName $label
                    lappend pins [json::write string [DboTclHelper_sGetConstCharPtr $label]]
                }
            } finally {delete_DboPartInstPinsIter $pit}
            set sch [child_schematic $d $page $st]
            set pg [nonnull [$sch GetPage [cs $page] $st]]
            lappend pageList $pg
            set ports {}
            set pit [nonnull [$pg NewPortsIter $st]]
            try {
                for {set port [$pit NextPort $st]} {$port ne "NULL"} {set port [$pit NextPort $st]} {
                    set label [cs ""]
                    $port GetName $label
                    lappend ports [json::write string [DboTclHelper_sGetConstCharPtr $label]]
                }
            } finally {delete_DboPagePortsIter $pit}
            lappend blocks [json::write object page [json::write string $page] view [json::write string [DboTclHelper_sGetConstCharPtr $view]] ports [json::write array {*}$pins] child_ports [json::write array {*}$ports]]
        }
    } finally {delete_DboPagePartInstsIter $it}
    return [read_pages $name [path $name] $pageList blocks [json::write array {*}$blocks] flat_nets [flat_nets $name]]
}
