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
    variable expandStatus
    variable busy 0
    file mkdir $root
}
source [file join [file dirname [info script]] hierarchy.tcl]
source [file join [file dirname [info script]] routing.tcl]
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
        if {$kind ni {IC R C L OLB}} {error "Unsupported component kind"}
        set pins [dict get $c pins]
        if {$kind eq "OLB"} {
            set index [dict get $c unit]
            if {![string is integer -strict $index] || $index<0 || $index>63} {error "Invalid device index"}
            if {![dict exists [libraries] [string tolower [dict get $c library]]]} {error "Unknown OLB"}
            if {![regexp {^[a-zA-Z0-9_ .+/@()-]{1,100}$} [dict get $c symbol]]} {error "Invalid package name"}
            if {[dict size $pins]<1 || [dict size $pins]>512} {error "Invalid OLB pin count"}
        } elseif {[dict size $pins] < 2 || [dict size $pins] > 64} {error "Invalid pin count"}
        if {[lsort [dict keys $pins]] ne [lsort [dict keys [dict get $c connections]]]} {error "Pin map mismatch"}
        dict for {num pin} $pins {
            if {$kind eq "OLB"} {
                if {![regexp {^[A-Za-z0-9]{1,8}$} $num]} {error "Invalid OLB pin number"}
            } elseif {![regexp {^([1-9][0-9]*|[A-Z][A-Z0-9]{0,7})$} $num]} {error "Invalid pin number"}
            if {$kind eq "IC"} {ident [dict get $pin name]}
            ident [dict get $c connections $num]
        }
        set value [dict get $c value]
        if {[string length $value] > 100 || [regexp {[\x00-\x1f]} $value]} {error "Invalid value"}
    }
}
proc ::capture_bridge::symbol {d c st} {
    set kind [dict get $c kind]
    if {$kind eq "OLB"} {
        set libpath [dict get [libraries] [string tolower [dict get $c library]]]
        set lib [nonnull [[session] GetLib [cs $libpath] $st]]
        set source [nonnull [$lib GetPackage [cs [dict get $c symbol]] $st]]
        set pkgname "OLB_[dict get $c ref]"
        if {[dict exists $c physical_ref]} {set pkgname "OLB_[ident [dict get $c physical_ref]]"}
        set pkg [$d GetPackage [cs $pkgname] $st]
        if {$pkg eq "NULL"} {set pkg [nonnull [$d CopyPackageAll $source [cs $pkgname] $st]]}
        set dev [nonnull [$pkg GetDevice [dict get $c unit] $st]]
        set cell [nonnull [$dev GetCell $st]]
        return [list [nonnull [$cell FindPart 0 $st]] $dev $pkgname]
    }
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
    if {[dict exists $c physical_ref]} {
        set name "MCP_[ident [dict get $c physical_ref]]"
        set pkg [nonnull [$d GetPackage [cs $name] $st]]
        set dev [nonnull [$pkg GetDevice [dict get $c unit] $st]]
        set cell [nonnull [$dev GetCell $st]]
        return [list [nonnull [$cell FindPart 0 $st]] $dev $name]
    }
    set pkg [nonnull [$d NewPackage [cs $name] $st]]
    check [$pkg SetReferenceTemplate [cs U]]
    lassign [make_unit $d $pkg $name $c 0 $st] sym dev
    check [$d SavePackageAll $pkg]
    return [list $sym $dev $name]
}
proc ::capture_bridge::prepare_packages {d parts st} {
    set groups {}
    foreach c $parts {
        if {[dict get $c kind] ne "IC" || ![dict exists $c physical_ref]} {continue}
        set base [ident [dict get $c physical_ref]]
        set unit [dict get $c unit]
        if {![string is integer -strict $unit] || $unit<0 || $unit>25 || [dict exists $groups $base $unit]} {
            error "Invalid package unit"
        }
        dict set groups $base $unit $c
    }
    dict for {base units} $groups {
        set name "MCP_$base"
        set pkg [nonnull [$d NewPackage [cs $name] $st]]
        check [$pkg SetReferenceTemplate [cs U]]
        # Finish all cells and devices before committing the package to Capture.
        for {set n 0} {$n<[dict size $units]} {incr n} {
            set c [dict get $units $n]
            make_unit $d $pkg "SECTION_[dict get $c ref]" $c $n $st
        }
        if {[$pkg GetSize $st]!=[dict size $units]} {error "Package unit count mismatch"}
        check [$d SavePackageAll $pkg]
    }
}
proc ::capture_bridge::make_unit {d pkg name c unit st} {
    set pins [dict get $c pins]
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
    set dev [nonnull [$pkg NewDevice [cs [format %c [expr {65+$unit}]]] $unit $cell $st]]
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
    return [list $sym $dev]
}
proc ::capture_bridge::place_bus {pg trunk st} {
    set prefix [ident [dict get $trunk name]]
    foreach k {x y start end} {
        set v [dict get $trunk $k]
        if {![string is integer -strict $v] || $v<0 || $v>2500} {error "Invalid bus parameter"}
        set $k $v
    }
    set count [expr {abs($end-$start)+1}]
    if {$count<2 || $count>64 || $y+30*$count+40>2700} {error "Invalid bus width or height"}
    set step [expr {$start<$end ? 1 : -1}]
    set label [format {%s[%d..%d]} $prefix $start $end]
    set finish [expr {$y+30*$count+20}]
    set bus [nonnull [$pg NewWireBus $st [cs $label] [point $x $y] [point $x $finish]]]
    check $st
    nonnull [$bus NewAlias $st [cs $label] [point $x $y] [font] 0 48]
    check $st
    for {set i 0} {$i<$count} {incr i} {
        set pin [expr {$start+$i*$step}]
        set py [expr {$y+20+30*$i}]
        set src [point $x $py]
        set tip [point [expr {$x+10}] [expr {$py+10}]]
        set tail [point [expr {$x+100}] [expr {$py+10}]]
        nonnull [$pg NewBusEntry $st $src $tip]
        set wire [nonnull [$pg NewWireScalar $st $tip $tail]]
        nonnull [$wire NewAlias $st [cs "$prefix$pin"] $tail [font] 0 48]
        check $st
    }
}
proc ::capture_bridge::generate {spec} {
    require_closed_editor
    variable designs
    validate $spec
    set name [dict get $spec name]
    set filename [path $name]
    if {[file exists $filename] || [dict exists $designs $name]} {error "Design already exists; choose a new name"}
    set st [DboState]
    set d [nonnull [[session] CreateDesign [cs $filename] $st]]
    dict set designs $name $d
    # Do not expose partially initialized Capture database pointers.
    try {
        set sch [nonnull [$d NewSchematic [cs SCHEMATIC1] $st]]
        check [$d SetRoot $sch]
        set hierarchical [expr {[dict exists $spec hierarchical] && [dict get $spec hierarchical]}]
        if {$hierarchical} {
            set rootPage [nonnull [$sch NewPage $st [cs PAGE1] 1]]
            $rootPage SetPageSizeInfo 2900 2800 10 0
            set portSymbol [port_symbol $d $st]
        }
        set pageMap [dict create]
        set netPages [dict create]
        foreach c [dict get $spec components] {
            set pageName [dict get $c page]
            dict for {pin net} [dict get $c connections] {dict set netPages $net $pageName 1}
            if {![dict exists $pageMap $pageName]} {
                if {$hierarchical} {
                    set child [nonnull [$d NewSchematic [cs "SUB_$pageName"] $st]]
                    set pg [nonnull [$child NewPage $st [cs $pageName] 1]]
                } else {
                    set pg [nonnull [$sch NewPage $st [cs $pageName] [expr {[dict size $pageMap]+1}]]]
                }
                $pg SetPageSizeInfo 2900 2800 10 0
                dict set pageMap $pageName $pg
            }
        }
        prepare_packages $d [dict get $spec components] $st
        set tips {}
        set obstacles {}
        set route [expr {[dict exists $spec route_pairs] && [dict get $spec route_pairs]}]
        if {$hierarchical} {
            variable children
            set children($name) [dict keys $pageMap]
            if {[llength $children($name)]>16} {error "Too many child blocks"}
            set index 0
            foreach pageName $children($name) {
                set ports {}
                dict for {net refs} $netPages {
                    if {[dict size $refs]>1 && [dict exists $refs $pageName]} {lappend ports $net}
                }
                if {[llength $ports]<1 || [llength $ports]>16} {error "Invalid port count"}
                place_block $rootPage $pageName $ports $index $st
                incr index
            }
        }
        set offPages [dict create]
        set offSymbol NULL
        foreach c [dict get $spec components] {
            set pageName [dict get $c page]
            set pg [dict get $pageMap $pageName]
            lassign [symbol $d $c $st] sym dev pkgname
            set ref [dict get $c ref]
            set x [dict get $c x]; set y [dict get $c y]
            set baseRef $ref
            if {[dict exists $c physical_ref]} {set baseRef [ident [dict get $c physical_ref]]}
            set inst [nonnull [$pg NewPlacedInst $st [cs $baseRef] [cs $pkgname] $sym $dev [point $x $y]]]
            check [$inst SetReference [cs $baseRef]]
            check [$inst SetEffectivePropStringValue [cs Value] [cs [dict get $c value]]]
            if {[dict exists $c footprint]} {
                set footprint [dict get $c footprint]
                if {![regexp {^[A-Za-z0-9_.+-]{1,100}$} $footprint]} {error "Invalid footprint"}
                check [$inst SetEffectivePropStringValue [cs {PCB Footprint}] [cs $footprint]]
            }
            if {$route} {
                set bbox [$inst GetOffsetBoundingBox $st]
                set tl [DboTclHelper_sGetCRectTopLeft $bbox]
                set br [DboTclHelper_sGetCRectBottomRight $bbox]
                dict lappend obstacles $pageName [rectangle [list [DboTclHelper_sGetCPointX $tl] [DboTclHelper_sGetCPointY $tl]] [list [DboTclHelper_sGetCPointX $br] [DboTclHelper_sGetCPointY $br]] 5]
            }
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
                    if {[dict get $c kind] eq "OLB"} {
                        if {[$p GetIsGlobal $st] && ![$p GetIsVisible $st]} {
                            set pname [cs ""]
                            $p GetPinName $pname
                            if {[DboTclHelper_sGetConstCharPtr $pname] ne [dict get $c connections $num]} {
                                error "Hidden global pin name mismatch at $ref.$num"
                            }
                            continue
                        }
                        set base [$p GetOffsetStartPoint $st]
                        set dx [expr {$px-[DboTclHelper_sGetCPointX $base]}]
                        set dy [expr {$py-[DboTclHelper_sGetCPointY $base]}]
                        if {($dx==0)==($dy==0)} {error "Unsupported pin orientation at $ref.$num"}
                        set ex [expr {$px+40*(($dx>0)-($dx<0))}]
                        set ey [expr {$py+40*(($dy>0)-($dy<0))}]
                    } elseif {[dict get $c kind] eq "C"} {
                        set ey [expr {$py + ($num eq "1" ? -30 : 30)}]
                    } else {
                        set leftLen [expr {[dict get $c kind] eq "IC" ? 110 : 40}]
                        set ex [expr {$px + ($px <= $x ? -$leftLen : 40)}]
                    }
                    dict set tips $ref $num [list $pageName $ex $ey [dict get $c connections $num] $px $py]
                    set wire [nonnull [$pg NewWireScalar $st [point $px $py] [point $ex $ey]]]
                    nonnull [$wire NewAlias $st [cs [dict get $c connections $num]] [point $ex $ey] [font] 0 48]
                    check $st
                    set netName [dict get $c connections $num]
                    if {[dict size [dict get $netPages $netName]] > 1 && ![dict exists $offPages $pageName $netName]} {
                        if {$hierarchical} {
                            set port [nonnull [$pg NewPort $st [cs $netName] $portSymbol [point $ex $ey]]]
                            set portHot [$port GetOffsetHotSpot $st]
                            if {[DboTclHelper_sGetCPointX $portHot]!=$ex || [DboTclHelper_sGetCPointY $portHot]!=$ey} {
                                nonnull [$pg NewWireScalar $st [point $ex $ey] $portHot]
                            }
                            dict set offPages $pageName $netName 1
                            continue
                        }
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
        if {$route} {route_pairs $name $spec $pageMap $tips $obstacles $st}
        if {[dict exists $spec joins]} {
            foreach pair [dict get $spec joins] {
                lassign $pair first last
                lassign [dict get $tips $first 2] pa x1 y1 net1
                lassign [dict get $tips $last 1] pb x2 y2 net2
                if {$pa ne $pb || $y1!=$y2 || $x1>=$x2 || $net1 ne $net2} {error "Invalid direct connection"}
                set pg [dict get $pageMap $pa]
                nonnull [$pg NewWireScalar $st [point $x1 $y1] [point $x2 $y2]]
                check $st
            }
        }
        if {[dict exists $spec bus_trunks]} {
            foreach trunk [dict get $spec bus_trunks] {
                place_bus [dict get $pageMap [dict get $trunk page]] $trunk $st
            }
        }
        save_children $name $d $st
        persist $d $st
        if {![file exists $filename] || [file size $filename] == 0} {error "Save did not create a nonempty design"}
    } on error {message options} {
        dict unset designs $name
        return -code error "Generation failed for $name. Session access disabled for this design: $message"
    }
    # Expand only a newly generated design with incomplete page-net IDs.
    # Running Expand repeatedly on a persisted design can duplicate nets.
    set observed [reload $name]
    if {$hierarchical || [dict size $pageMap] == 1} {return $observed}
    set incomplete 0
    foreach c [dict get [json::json2dict $observed] components] {
        foreach pin [dict get $c pins] {
            if {![dict get $pin schematic_net_id]} {set incomplete 1}
        }
    }
    if {$incomplete} {
        variable expandStatus
        set st [DboState]
        set d [design $name]
        set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
        check [$sch ReadAllPages]
        set expandStatus($name) [[$sch Expand] Code]
        if {$expandStatus($name) ni {0 1021 1022}} {error "Expansion failed: $expandStatus($name)"}
        persist $d $st
        set observed [reload $name]
    }
    return $observed
}
proc ::capture_bridge::load_saved {name} {
    variable designs
    variable expandStatus
    set st [DboState]
    set d [nonnull [[session] GetDesignAndSchematics [cs [path $name]] $st]]
    dict set designs $name $d
    set sch [nonnull [$d GetSchematic [cs SCHEMATIC1] $st]]
    if {[$sch GetPageCount $st]>1 && ![info exists expandStatus($name)]} {
        set expandStatus($name) 0
    }
    return [inspect $name]
}
proc ::capture_bridge::reload {name} {
    variable designs
    set d [design $name]
    set st [DboState]
    if {$d eq "NULL"} {
        return [load_saved $name]
    }
    if {[$d IsModified $st]} {error "Unsaved changes: save before reopening"}
    check $st
    require_closed_editor
    if {![file exists [path $name]]} {error "Saved design does not exist"}
    check [[session] RemoveDesign $d]
    # Keep the managed name for a safe retry if reading the saved DSN fails.
    dict set designs $name NULL
    return [load_saved $name]
}
proc ::capture_bridge::require_closed_editor {} {
    if {[catch {GetActivePage} activePage]} {
        if {![string match {*Command Requires SchematicView*} $activePage]} {error $activePage}
    } elseif {$activePage ne "NULL"} {error "Close schematic editors before DB reload"}
}
proc ::capture_bridge::inspect {name} {
    set d [design $name]
    set st [DboState]
    variable expandStatus
    variable children
    if {[info exists children($name)]} {return [inspect_blocks $name $d $st]}
    variable routes
    set extra {}
    if {[info exists routes($name)]} {lappend extra routes $routes($name)}
    if {[info exists expandStatus($name)]} {
        lappend extra expand_status $expandStatus($name) flat_nets [flat_nets $name]
    }
    return [read_pages $name [path $name] [pages $d $st] {*}$extra]
}
proc ::capture_bridge::read_pages {name filename pageList args} {
    set st [DboState]
    set components {}
    set count 0
    set pageNames {}
    set segments {}; set buses {}; set entries 0
    foreach pg $pageList {
    set pageName [cs ""]; $pg GetName $pageName
    lappend pageNames [json::write string [DboTclHelper_sGetConstCharPtr $pageName]]
    set it [$pg NewPartInstsIter $st]
    try {
        for {set inst [$it NextPartInst $st]} {$inst ne "NULL"} {set inst [$it NextPartInst $st]} {
            set ref [cs ""]; $inst GetReference $ref
            set physical [cs ""]; $inst GetReferenceDesignator $physical
            set baseRef [DboTclHelper_sGetConstCharPtr $ref]
            set displayRef $baseRef
            set packageName [cs ""]
            set packageSize 1
            set unit 0
            if {[$inst GetObjectType]==$::DboBaseObject_PLACED_INSTANCE} {
                set placed [DboPartInstToDboPlacedInst $inst]
                set dev [$placed GetDevice $st]
                if {$dev ne "NULL"} {
                    set pkg [nonnull [$dev GetOwner]]
                    $pkg GetName $packageName
                    set packageSize [$pkg GetSize $st]
                    set unit [$dev GetPosition $st]
                    if {$packageSize>1} {
                        set tag [cs ""]
                        $dev GetDesignator $tag
                        append displayRef [DboTclHelper_sGetConstCharPtr $tag]
                    }
                }
            }
            set value [cs ""]; $inst GetEffectivePropStringValue [cs Value] $value
            set footprint [cs ""]
            $inst GetEffectivePropStringValue [cs {PCB Footprint}] $footprint
            set pos [$inst GetLocation $st]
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
            lappend components [json::write object physical_ref [json::write string $baseRef] package_name [json::write string [DboTclHelper_sGetConstCharPtr $packageName]] package_size $packageSize unit $unit reference_designator [json::write string [DboTclHelper_sGetConstCharPtr $physical]] x [DboTclHelper_sGetCPointX $pos] y [DboTclHelper_sGetCPointY $pos] footprint [json::write string [DboTclHelper_sGetConstCharPtr $footprint]] ref [json::write string $displayRef] value [json::write string [DboTclHelper_sGetConstCharPtr $value]] page [json::write string [DboTclHelper_sGetConstCharPtr $pageName]] pins [json::write array {*}$pins]]
        }
    } finally {delete_DboPagePartInstsIter $it}
    set wit [$pg NewWiresIter $st]
    set pgLabel [json::write string [DboTclHelper_sGetConstCharPtr $pageName]]
    incr entries [$pg GetBusEntryCount $st]
    try {
        for {set wire [$wit NextWire $st]} {$wire ne "NULL"} {set wire [$wit NextWire $st]} {
            incr count
            set a [$wire GetStartPoint $st]
            set b [$wire GetEndPoint $st]
            set coords [list page $pgLabel x1 [DboTclHelper_sGetCPointX $a] y1 [DboTclHelper_sGetCPointY $a] x2 [DboTclHelper_sGetCPointX $b] y2 [DboTclHelper_sGetCPointY $b]]
            if {[$wire GetObjectType] == $::DboBaseObject_WIRE_BUS} {
                set busName [cs ""]
                $wire GetNetName $busName
                lappend buses [json::write object {*}$coords name [json::write string [DboTclHelper_sGetConstCharPtr $busName]]]
            } else {
                lappend segments [json::write object {*}$coords]
            }
        }
    } finally {delete_DboPageWiresIter $wit}
    }
    return [json::write object name [json::write string $name] path [json::write string $filename] pages [json::write array {*}$pageNames] components [json::write array {*}$components] wire_count $count segments [json::write array {*}$segments] buses [json::write array {*}$buses] bus_entry_count $entries {*}$args]
}
proc ::capture_bridge::libraries {} {
    set base [file normalize [file join [file dirname [info nameofexecutable]] .. capture library]]
    set paths [dict create]
    foreach dir [list $base [file join $base pspice]] {
        foreach f [glob -nocomplain -types f -directory $dir *.olb] {
            set rel [string range $f [expr {[string length $base]+1}] end]
            dict set paths [string tolower $rel] $f
        }
    }
    return $paths
}
proc ::capture_bridge::capabilities {} {
    session
    set libs {}
    foreach key [lsort [dict keys [libraries]]] {lappend libs [json::write string $key]}
    set apis {}
    foreach api {COrDRCTclInterface_CleanAndRunOnlineDRC GetActivePage DboSession_SaveDesign DboPage_NewOffPageConnector DboPage_NewWireScalar DboPage_NewWireBus DboPage_NewPlacedInst DboPage_NewPort DboLib_NewPackage DboPackage_NewDevice DboPage_NewJunction DboPage_NewGlobal} {
        lappend apis $api [expr {[llength [info commands ::$api]] ? "true" : "false"}]
    }
    return [json::write object protocol 3 libraries [json::write array {*}$libs] available_commands [json::write object {*}$apis]]
}
proc ::capture_bridge::library_search {request} {
    set key [string tolower [dict get $request library]]
    set paths [libraries]
    if {![dict exists $paths $key]} {error "Choose a library from capture_capabilities"}
    set query [string tolower [dict get $request query]]
    set limit [dict get $request limit]
    if {![string is integer -strict $limit] || $limit<1 || $limit>200 || [string length $query]>100} {error "Invalid search"}
    set st [DboState]
    set lib [nonnull [[session] GetLib [cs [dict get $paths $key]] $st]]
    set it [nonnull [$lib NewPackagesIter $st]]
    set matches {}
    set total 0
    try {
        for {set pkg [$it NextPackage $st]} {$pkg ne "NULL"} {set pkg [$it NextPackage $st]} {
            set name [cs ""]
            $pkg GetName $name
            set value [DboTclHelper_sGetConstCharPtr $name]
            if {$query eq "" || [string first $query [string tolower $value]] >= 0} {
                incr total
                if {$total <= $limit} {lappend matches [json::write string $value]}
            }
        }
    } finally {delete_DboLibPackagesIter $it}
    return [json::write object library [json::write string $key] total $total packages [json::write array {*}$matches]]
}
proc ::capture_bridge::edit_copy {request} {
    variable designs
    set name [ident [dict get $request name]]
    set src [path [dict get $request source]]
    set dst [path $name]
    if {[file exists $dst] || [dict exists $designs $name]} {error "Destination already exists"}
    if {![file isfile $src] || [file type $src] ne "file"} {error "Source DSN unavailable"}
    require_closed_editor
    set edits [dict get $request edits]
    if {[llength $edits]<1 || [llength $edits]>500} {error "Invalid edit count"}
    set changes {}
    foreach edit $edits {
        set ref [ident [dict get $edit ref]]
        if {[dict exists $changes $ref] || [dict size $edit]<2} {error "Duplicate or empty edit"}
        dict for {field value} $edit {
            switch -- $field {
                ref {}
                value {
                    if {[string trim $value] eq "" || [string length $value]>100 || [regexp {[[:cntrl:]]} $value]} {error "Invalid value"}
                }
                footprint {
                    if {![regexp {^[A-Za-z0-9_.+-]{1,100}$} $value]} {error "Invalid footprint"}
                }
                default {error "Unsupported property"}
            }
        }
        dict set changes $ref [dict remove $edit ref]
    }
    file copy -- $src $dst
    set st [DboState]
    set d [nonnull [[session] GetDesignAndSchematics [cs $dst] $st]]
    dict set designs $name $d
    set targets {}
    foreach pg [pages $d $st] {
        set it [$pg NewPartInstsIter $st]
        try {
            for {set inst [$it NextPartInst $st]} {$inst ne "NULL"} {set inst [$it NextPartInst $st]} {
                set text [cs ""]
                $inst GetReference $text
                set ref [DboTclHelper_sGetConstCharPtr $text]
                if {![dict exists $changes $ref]} {continue}
                if {[dict exists $targets $ref]} {error "Ambiguous reference $ref"}
                dict set targets $ref $inst
            }
        } finally {delete_DboPagePartInstsIter $it}
    }
    if {[dict size $targets]!=[dict size $changes]} {error "Missing reference in copy $name"}
    set props [dict create value Value footprint {PCB Footprint}]
    dict for {ref fields} $changes {
        set inst [dict get $targets $ref]
        dict for {key value} $fields {
            check [$inst SetEffectivePropStringValue [cs [dict get $props $key]] [cs $value]]
        }
    }
    persist $d $st
    set result [reload $name]
    foreach part [dict get [json::json2dict $result] components] {
        set ref [dict get $part ref]
        if {[dict exists $changes $ref]} {
            dict for {key value} [dict get $changes $ref] {
                if {[dict get $part $key] ne $value} {error "Property verification failed at $ref.$key"}
            }
            dict unset changes $ref
        }
    }
    if {[dict size $changes]} {error "Reference missing after reload"}
    return $result
}
proc ::capture_bridge::library_part {request} {
    set key [string tolower [dict get $request library]]
    set symbol [dict get $request symbol]
    set paths [libraries]
    if {![dict exists $paths $key] || ![regexp {^[a-zA-Z0-9_ .+/@()-]{1,100}$} $symbol]} {error "Unknown library or invalid package"}
    set st [DboState]
    set lib [nonnull [[session] GetLib [cs [dict get $paths $key]] $st]]
    set pkg [nonnull [$lib GetPackage [cs $symbol] $st]]
    set it [nonnull [$pkg NewDevicesIter $st]]
    set units {}
    try {
        for {set dev [$it NextDevice $st]} {$dev ne "NULL"} {set dev [$it NextDevice $st]} {
            set designator [cs ""]
            $dev GetDesignator $designator
            set cell [nonnull [$dev GetCell $st]]
            set sym [nonnull [$cell FindPart 0 $st]]
            set pit [nonnull [$sym NewLPinsIter $st]]
            set pins {}
            try {
                for {set pin [$pit NextPin $st]} {$pin ne "NULL"} {set pin [$pit NextPin $st]} {
                    set num [cs ""]
                    set label [cs ""]
                    $dev GetPinNumber [$pin GetPinPosition $st] $num
                    $pin GetPinName $label
                    lappend pins [json::write object number [json::write string [DboTclHelper_sGetConstCharPtr $num]] name [json::write string [DboTclHelper_sGetConstCharPtr $label]] type_code [$pin GetPinType $st] visible [$pin GetIsVisible $st] global_pin [$pin GetIsGlobal $st]]
                }
            } finally {delete_DboLibPartPinsIter $pit}
            lappend units [json::write object unit [$dev GetPosition $st] designator [json::write string [DboTclHelper_sGetConstCharPtr $designator]] pins [json::write array {*}$pins]]
        }
    } finally {delete_DboPackageDevicesIter $it}
    return [json::write object library [json::write string $key] symbol [json::write string $symbol] units [json::write array {*}$units]]
}
proc ::capture_bridge::flat_nets {name} {
    set d [nonnull [design $name]]
    set st [DboState]
    set nets {}
    set root [$d GetRootOccurrence $st]
    if {$root eq "NULL" || ![$d isFlatNetsPresent]} {
        return [json::write object name [json::write string $name] available false nets {[]}]
    }
    set st [DboState]
    set it [nonnull [$d NewFlatNetsIter $st]]
    try {
        for {set net [$it NextFlatNet $st]} {$net ne "NULL"} {set net [$it NextFlatNet $st]} {
            set label [cs ""]
            $net GetName $label
            set nodes {}
            set pit [nonnull [$net NewPortOccurrencesIter $st $::IterDefs_PRIMITIVES]]
            try {
                for {set port [$pit NextPortOccurrence $st]} {$port ne "NULL"} {set port [$pit NextPortOccurrence $st]} {
                    set ref [cs ""]
                    set num [cs ""]
                    set parent [nonnull [$port GetParent]]
                    $parent GetEffectivePropStringValue [cs Reference] $ref
                    $port GetEffectivePropStringValue [cs Number] $num
                    lappend nodes [json::write string "[DboTclHelper_sGetConstCharPtr $ref].[DboTclHelper_sGetConstCharPtr $num]"]
                }
            } finally {delete_DboFlatNetPortOccurrencesIter $pit}
            lappend nets [json::write object net [json::write string [DboTclHelper_sGetConstCharPtr $label]] nodes [json::write array {*}$nodes]]
        }
    } finally {delete_DboDesignFlatNetsIter $it}
    return [json::write object name [json::write string $name] available [expr {[llength $nets] ? "true" : "false"}] nets [json::write array {*}$nets]]
}
proc ::capture_bridge::list_designs {} {
    variable designs
    variable root
    set active {}
    dict for {key obj} $designs {
        if {$obj ne "NULL"} {dict set active [string toupper $key] $key}
    }
    set rows {}
    foreach f [lsort -nocase [glob -nocomplain -types f -directory $root *.dsn]] {
        set key [file rootname [file tail $f]]
        if {[catch {ident $key}] || [file type $f] ne "file"} {continue}
        set managed [dict exists $active [string toupper $key]]
        if {$managed} {set key [dict get $active [string toupper $key]]}
        lappend rows [json::write object name [json::write string $key] bytes [file size $f] managed [expr {$managed ? "true" : "false"}]]
    }
    return [json::write object designs [json::write array {*}$rows]]
}
proc ::capture_bridge::drc {request} {
    set expected [ident [dict get $request expected_design]]
    set rerun [dict get $request rerun]
    if {$rerun ni {true false}} {error "Specify a boolean rerun flag"}
    set d [GetActivePMDesign]
    if {$d eq "NULL" || $d eq ""} {
        return [json::write object enabled false rerun false reason [json::write string "No active project"]]
    }
    set text [cs ""]
    check [$d GetName $text]
    set fullname [DboTclHelper_sGetConstCharPtr $text]
    set base [file rootname [file tail $fullname]]
    if {![string equal -nocase $base $expected]} {error "Select the expected DSN in the project manager"}
    if {![capIsOnlineDrcEnabled]} {
        return [json::write object enabled false design [json::write string $base] rerun false reason [json::write string "Online DRC disabled"]]
    }
    set data [list enabled true design [json::write string $base] rerun $rerun]
    if {$rerun} {
        set status [COrDRCTclInterface_CleanAndRunOnlineDRC $d]
        lappend data run_result [json::write string $status]
    }
    set label [DboTclHelper_sMakeStdStr $fullname]
    foreach kind {Physical Electrical} {
        set cmd COrDRCTclInterface_Get${kind}DRCCount
        lappend data [string tolower $kind]_errors [$cmd $label $::COrDRCTclInterface_DRC_ERROR]
        lappend data [string tolower $kind]_warnings [$cmd $label $::COrDRCTclInterface_DRC_WARNING]
    }
    return [json::write object {*}$data]
}
proc ::capture_bridge::dispatch {request} {
    variable designs
    set cmd [dict get $request command]
    switch -- $cmd {
        drc {return [drc $request]}
        list_designs {return [list_designs]}
        library_part {return [library_part $request]}
        flat_nets {return [flat_nets [dict get $request name]]}
        edit_copy {return [edit_copy $request]}
        capabilities {return [capabilities]}
        library_search {return [library_search $request]}
        active_page {return [read_pages ACTIVE "" [list [nonnull [GetActivePage]]]]}
        status {return [json::write object tcl_version [json::write string [info patchlevel]] capture_session_available true save_api_available [expr {[llength [info commands DboSession_SaveDesign]] > 0 ? "true" : "false"}] output_directory [json::write string $::capture_bridge::root]]}
        generate {return [generate [dict get $request circuit]]}
        inspect {return [inspect [dict get $request name]]}
        save {
            set name [dict get $request name]
            set d [design $name]
            set st [DboState]
            save_children $name $d $st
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
