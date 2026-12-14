# In-process Capture X 26.1 bridge. JSON data only; never evaluates received Tcl.
package require json
package require json::write
json::write indented 0
namespace eval ::capture_bridge {
    variable root [file normalize [file join [file dirname [info script]] runtime designs]]
    variable designs
    if {![info exists designs]} {set designs [dict create]}
    variable buffers
    variable timers
    variable listener
    variable busy 0
    file mkdir $root
}
proc ::capture_bridge::cs {text} {DboTclHelper_sMakeCString $text}
proc ::capture_bridge::point {x y} {DboTclHelper_sMakeCPoint $x $y}
proc ::capture_bridge::check {status} {
    if {[$status Failed]} {error "Capture database operation failed"}
}
proc ::capture_bridge::nonnull {object} {
    if {$object eq "NULL" || $object eq ""} {error "Capture returned a null object"}
    return $object
}
proc ::capture_bridge::ident {text} {
    if {![regexp {^[A-Za-z][A-Za-z0-9_+-]{0,63}$} $text]} {error "Invalid identifier"}
    return $text
}
proc ::capture_bridge::session {} {
    set s [nonnull $::DboSession_s_pDboSession]
    DboSession -this $s
    return $s
}
proc ::capture_bridge::font {} {
    DboTclHelper_sMakeLOGFONT Arial -10 0 0 0 400 0 0 0 0 7 0 1 16
}
proc ::capture_bridge::path {name} {
    variable root
    file join $root "[ident $name].dsn"
}
proc ::capture_bridge::design {name} {
    variable designs
    ident $name
    if {![dict exists $designs $name]} {error "Design is not managed by this bridge session"}
    return [dict get $designs $name]
}
proc ::capture_bridge::page {d st} {
    set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
    nonnull [$sch GetPage [cs PAGE1] $st]
}
proc ::capture_bridge::pages {d st} {
    set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
    set result {}
    set it [$sch NewPagesIter $st]
    try {
        for {set pg [$it NextPage $st]} {$pg ne "NULL"} {set pg [$it NextPage $st]} {lappend result $pg}
    } finally {delete_DboSchematicPagesIter $it}
    return $result
}
proc ::capture_bridge::persist {d st} {
    set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
    foreach pg [pages $d $st] {check [$sch SavePage $pg]}
    check [$d SaveSchematic $sch]
    check [[session] SaveDesign $d]
    # DB saves do not reset the library's modification flag in Capture 26.1.
    # Never clear it until every save above has succeeded.
    $d ClearModified
}
proc ::capture_bridge::validate {spec} {
    ident [dict get $spec name]
    set components [dict get $spec components]
    if {[llength $components] < 1 || [llength $components] > 100} {error "Invalid component count"}
    set refs {}
    foreach c $components {
        set ref [ident [dict get $c ref]]
        if {$ref in $refs} {error "Duplicate reference"}
        lappend refs $ref
        ident [dict get $c page]
        foreach axis {x y} {
            set value [dict get $c $axis]
            if {![string is integer -strict $value] || $value < 100 || $value > 2500 || $value % 10} {error "Invalid coordinate"}
        }
        set kind [dict get $c kind]
        if {$kind ni {IC R C L}} {error "Unsupported component kind"}
        set pins [dict get $c pins]
        if {[dict size $pins] < 2 || [dict size $pins] > 64} {error "Invalid pin count"}
        if {[lsort [dict keys $pins]] ne [lsort [dict keys [dict get $c connections]]]} {error "Pin map mismatch"}
        dict for {num pin} $pins {
            if {![regexp {^([1-9][0-9]*|[A-Z][A-Z0-9]{0,7})$} $num]} {error "Invalid pin number"}
            if {$kind eq "IC"} {ident [dict get $pin name]}
            ident [dict get $c connections $num]
        }
        set value [dict get $c value]
        if {[string length $value] > 100 || [regexp {[\x00-\x1f]} $value]} {error "Invalid value"}
    }
}
proc ::capture_bridge::symbol {d c st} {
    set kind [dict get $c kind]
    if {$kind ne "IC"} {
        # Resolve from this Capture executable, never an old hard-coded installation.
        set libpath [file normalize [file join [file dirname [info nameofexecutable]] .. capture library pspice analog.olb]]
        if {![file exists $libpath]} {error "analog.olb not found beside the running Capture installation"}
        set pkg [$d GetPackage [cs $kind] $st]
        if {$pkg eq "NULL"} {
            set lib [nonnull [[session] GetLib [cs $libpath] $st]]
            set source [nonnull [$lib GetPackage [cs $kind] $st]]
            set pkg [nonnull [$d CopyPackageAll $source [cs $kind] $st]]
        }
        set dev [nonnull [$pkg GetDevice 0 $st]]
        set cell [nonnull [$dev GetCell $st]]
        set sym [nonnull [$cell FindPart 0 $st]]
        return [list $sym $dev $kind]
    }
    set name "MCP_[dict get $c ref]"
    set pins [dict get $c pins]
    set pkg [nonnull [$d NewPackage [cs $name] $st]]
    check [$pkg SetReferenceTemplate [cs U]]
    set cell [nonnull [$d NewCell [cs $name] $st]]
    set sym [nonnull [$d NewPart [cs "$name.Normal"] $st]]
    check [$cell AddPart $sym]
    $sym SetCellPtr $cell
    $sym SetPackagePtr $pkg
    set height [expr {(([dict size $pins]+1)/2+1)*20}]
    check [$sym SetBoundingBox [DboTclHelper_sMakeCRect 0 0 140 $height]]
    check [$sym SetPinNumbersAreVisible 1]
    check [$sym SetPinNamesAreVisible 1]
    check [$sym SetPartValue [cs [dict get $c value]]]
    check [$sym SetReference [cs U]]
    foreach coords [list [list 0 0 140 0] [list 140 0 140 $height] [list 140 $height 0 $height] [list 0 $height 0 0]] {
        lassign $coords x1 y1 x2 y2
        $sym NewLine $st [point $x1 $y1] [point $x2 $y2] 0 0
        check $st
    }
    set dev [nonnull [$pkg NewDevice [cs A] 0 $cell $st]]
    set index 0
    set half [expr {([dict size $pins]+1)/2}]
    foreach number [lsort -dictionary [dict keys $pins]] {
        set x 0; set hx -10; set y [expr {($index+1)*20}]
        if {$index >= $half} {set x 140; set hx 150; set y [expr {($index-$half+1)*20}]}
        set pininfo [dict get $pins $number]
        set type 0
        if {[dict exists $pininfo type]} {
            switch -- [dict get $pininfo type] {output {set type 2} power {set type 7} passive {set type 4}}
        }
        set pin [nonnull [$sym NewSymbolPinScalar $st [cs [dict get $pininfo name]] $type [point $x $y] [point $hx $y] 1 $index]]
        check [$pin SetIsNumberVisible 1]
        check [$dev NewPinNumber [cs $number] [DboTclHelper_sMakeInt $index]]
        incr index
    }
    foreach {prop x y} [list {Part Reference} 0 -20 Value 0 -10] {
        set dp [$sym NewDisplayProp $st [cs $prop] [point $x $y] 0 [font] 48]
        check [$dp SetDisplayType 1]
    }
    check [$d SavePackageAll $pkg]
    return [list $sym $dev $name]
}
proc ::capture_bridge::generate {spec} {
    variable designs
    validate $spec
    set name [dict get $spec name]
    set filename [path $name]
    if {[file exists $filename] || [dict exists $designs $name]} {error "Design already exists; choose a new name"}
    set st [DboState]
    set d [nonnull [[session] CreateDesign [cs $filename] $st]]
    dict set designs $name $d
    # No rollback/delete on failure: preserve the partial design for inspection.
    try {
        set sch [nonnull [$d NewSchematic [cs SCHEMATIC1] $st]]
        check [$d SetRoot $sch]
        set pageMap [dict create]
        set netPages [dict create]
        foreach c [dict get $spec components] {
            dict for {pin net} [dict get $c connections] {dict set netPages $net [dict get $c page] 1}
        }
        set offPages [dict create]
        set offSymbol NULL
        foreach c [dict get $spec components] {
            set pageName [dict get $c page]
            if {![dict exists $pageMap $pageName]} {
                set pg [nonnull [$sch NewPage $st [cs $pageName]]]
                $pg SetPageSizeInfo 2900 2800 10 0
                dict set pageMap $pageName $pg
            }
            set pg [dict get $pageMap $pageName]
            lassign [symbol $d $c $st] sym dev pkgname
            set ref [dict get $c ref]
            set x [dict get $c x]; set y [dict get $c y]
            set inst [nonnull [$pg NewPlacedInst $st [cs $ref] [cs $pkgname] $sym $dev [point $x $y]]]
            check [$inst SetReference [cs $ref]]
            check [$inst SetEffectivePropStringValue [cs Value] [cs [dict get $c value]]]
            set it [$inst NewPinsIter $st]
            set seen {}
            try {
                for {set p [$it NextPin $st]} {$p ne "NULL"} {set p [$it NextPin $st]} {
                    set num [cs ""]; $p GetPinNumber $num
                    set num [DboTclHelper_sGetConstCharPtr $num]
                    lappend seen $num
                    if {![dict exists $c connections $num]} {error "Unexpected symbol pin $ref.$num"}
                    set hot [$p GetOffsetHotSpot $st]
                    set px [DboTclHelper_sGetCPointX $hot]; set py [DboTclHelper_sGetCPointY $hot]
                    set ex $px; set ey $py
                    if {[dict get $c kind] eq "C"} {
                        set ey [expr {$py + ($num eq "1" ? -30 : 30)}]
                    } else {
                        set leftLen [expr {[dict get $c kind] eq "IC" ? 110 : 40}]
                        set ex [expr {$px + ($px <= $x ? -$leftLen : 40)}]
                    }
                    set wire [nonnull [$pg NewWireScalar $st [point $px $py] [point $ex $ey]]]
                    nonnull [$wire NewAlias $st [cs [dict get $c connections $num]] [point $ex $ey] [font] 0 48]
                    check $st
                    set netName [dict get $c connections $num]
                    if {[dict size [dict get $netPages $netName]] > 1 && ![dict exists $offPages $pageName $netName]} {
                        if {$offSymbol eq "NULL"} {
                            set caplib [file normalize [file join [file dirname [info nameofexecutable]] .. capture library capsym.olb]]
                            set lib [nonnull [[session] GetLib [cs $caplib] $st]]
                            set source [nonnull [$lib GetOffPageSymbol [cs OFFPAGELEFT-L] $st]]
                            $d CopySymbol $source [cs MCP_OFFPAGE] $st
                            check $st
                            set offSymbol [nonnull [$d GetOffPageSymbol [cs MCP_OFFPAGE] $st]]
                            check [$d SaveOffPageSymbol $offSymbol]
                        }
                        set off [nonnull [$pg NewOffPageConnector $st [cs $netName] $offSymbol [point $ex $ey]]]
                        set hot [$off GetOffsetHotSpot $st]
                        set ox [DboTclHelper_sGetCPointX $hot]; set oy [DboTclHelper_sGetCPointY $hot]
                        if {$ox != $ex || $oy != $ey} {
                            nonnull [$pg NewWireScalar $st [point $ex $ey] [point $ox $oy]]
                        }
                        dict set offPages $pageName $netName 1
                    }
                }
            } finally {delete_DboPartInstPinsIter $it}
            if {[lsort $seen] ne [lsort [dict keys [dict get $c pins]]]} {error "Symbol pin readback mismatch for $ref"}
        }
        persist $d $st
        if {![file exists $filename] || [file size $filename] == 0} {error "Save did not create a nonempty design"}
    } on error {message options} {
        return -code error "Partial design $name retained: $message"
    }
    # Capture computes page connectivity when the saved design is loaded.
    return [reload $name]
}
proc ::capture_bridge::reload {name} {
    variable designs
    set d [design $name]
    set st [DboState]
    if {$d eq "NULL"} {
        dict set designs $name [nonnull [[session] GetDesignAndSchematics [cs [path $name]] $st]]
        return [inspect $name]
    }
    if {[$d IsModified $st]} {error "Unsaved changes: save before reopening"}
    check $st
    if {[catch {GetActivePage} activePage]} {
        if {![string match {*Command Requires SchematicView*} $activePage]} {error $activePage}
    } elseif {$activePage ne "NULL"} {error "Close schematic editors before DB reload"}
    if {![file exists [path $name]]} {error "Saved design does not exist"}
    check [[session] RemoveDesign $d]
    # Keep the managed name for a safe retry if reading the saved DSN fails.
    dict set designs $name NULL
    set st [DboState]
    dict set designs $name [nonnull [[session] GetDesignAndSchematics [cs [path $name]] $st]]
    return [inspect $name]
}
proc ::capture_bridge::inspect {name} {
    set d [design $name]
    set st [DboState]
    set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
    set components {}
    set count 0
    set pageNames {}
    foreach pg [pages $d $st] {
    set pageName [cs ""]; $pg GetName $pageName
    lappend pageNames [json::write string [DboTclHelper_sGetConstCharPtr $pageName]]
    set it [$pg NewPartInstsIter $st]
    try {
        for {set inst [$it NextPartInst $st]} {$inst ne "NULL"} {set inst [$it NextPartInst $st]} {
            set ref [cs ""]; $inst GetReference $ref
            set value [cs ""]; $inst GetEffectivePropStringValue [cs Value] $value
            set pins {}
            set pit [$inst NewPinsIter $st]
            try {
                for {set p [$pit NextPin $st]} {$p ne "NULL"} {set p [$pit NextPin $st]} {
                    set num [cs ""]; $p GetPinNumber $num
                    set pname [cs ""]; $p GetPinName $pname
                    set net [$p GetNet $st]; set netname [cs ""]
                    set netid 0
                    if {$net ne "NULL"} {
                        $net GetNetName $netname
                        set snet [$net GetSchematicNet]
                        if {$snet ne "NULL"} {set netid [$snet GetId $st]}
                    }
                    set hot [$p GetOffsetHotSpot $st]
                    lappend pins [json::write object number [json::write string [DboTclHelper_sGetConstCharPtr $num]] name [json::write string [DboTclHelper_sGetConstCharPtr $pname]] net [json::write string [DboTclHelper_sGetConstCharPtr $netname]] schematic_net_id $netid x [DboTclHelper_sGetCPointX $hot] y [DboTclHelper_sGetCPointY $hot]]
                }
            } finally {delete_DboPartInstPinsIter $pit}
            lappend components [json::write object ref [json::write string [DboTclHelper_sGetConstCharPtr $ref]] value [json::write string [DboTclHelper_sGetConstCharPtr $value]] page [json::write string [DboTclHelper_sGetConstCharPtr $pageName]] pins [json::write array {*}$pins]]
        }
    } finally {delete_DboPagePartInstsIter $it}
    set wit [$pg NewWiresIter $st]
    try {while {[$wit NextWire $st] ne "NULL"} {incr count}} finally {delete_DboPageWiresIter $wit}
    }
    return [json::write object name [json::write string $name] path [json::write string [path $name]] pages [json::write array {*}$pageNames] components [json::write array {*}$components] wire_count $count]
}
proc ::capture_bridge::dispatch {request} {
    variable designs
    set cmd [dict get $request command]
    switch -- $cmd {
        status {return [json::write object tcl_version [json::write string [info patchlevel]] capture_session_available true save_api_available [expr {[llength [info commands DboSession_SaveDesign]] > 0 ? "true" : "false"}] output_directory [json::write string $::capture_bridge::root]]}
        generate {return [generate [dict get $request circuit]]}
        inspect {return [inspect [dict get $request name]]}
        save {
            set name [dict get $request name]
            set d [design $name]
            set st [DboState]
            persist $d $st
            return [inspect $name]
        }
        reopen {
            set name [dict get $request name]
            return [reload $name]
        }
        default {error "Unsupported command"}
    }
}
proc ::capture_bridge::close_client {channel} {
    variable buffers; variable timers
    if {[info exists timers($channel)]} {after cancel $timers($channel); unset timers($channel)}
    unset -nocomplain buffers($channel)
    catch {close $channel}
}
proc ::capture_bridge::receive {channel} {
    variable buffers; variable busy
    if {[catch {read $channel 262145} chunk]} {close_client $channel; return}
    append buffers($channel) $chunk
    if {[string length $buffers($channel)] > 262144} {close_client $channel; return}
    if {[string first "\n" $buffers($channel)] < 0} {
        if {[eof $channel]} {close_client $channel}
        return
    }
    fileevent $channel readable {}
    if {$busy} {
        set response [json::write object ok false error [json::write string "Bridge busy"]]
    } else {
        set busy 1
        try {
            set request [json::json2dict [string trim $buffers($channel)]]
            set result [dispatch $request]
            set response [json::write object ok true result $result]
        } on error {message options} {
            set response [json::write object ok false error [json::write string $message]]
        } finally {set busy 0}
    }
    catch {puts $channel $response; flush $channel}
    close_client $channel
}
proc ::capture_bridge::accept {channel address port} {
    variable buffers; variable timers
    fconfigure $channel -blocking 0 -buffering line -encoding utf-8 -translation lf
    set buffers($channel) ""
    set timers($channel) [after 10000 [list ::capture_bridge::close_client $channel]]
    fileevent $channel readable [list ::capture_bridge::receive $channel]
}
if {![info exists ::capture_bridge::listener]} {
    set ::capture_bridge::listener [socket -server ::capture_bridge::accept -myaddr 127.0.0.1 47821]
}
puts "Capture bridge ready on 127.0.0.1:47821"
