# Conservative orthogonal wire joins. Endpoints retain their original net labels.
namespace eval ::capture_bridge {variable routes}

proc ::capture_bridge::rectangle {a b {margin 0}} {
    lassign $a x1 y1
    lassign $b x2 y2
    return [list [expr {min($x1,$x2)-$margin}] [expr {min($y1,$y2)-$margin}] [expr {max($x1,$x2)+$margin}] [expr {max($y1,$y2)+$margin}]]
}

proc ::capture_bridge::route_clear {points obstacles} {
    set prev [lindex $points 0]
    foreach next [lrange $points 1 end] {
        if {$prev eq $next} {return 0}
        lassign [rectangle $prev $next] x1 y1 x2 y2
        if {$x1<20 || $x2>2860 || $y1<20 || $y2>2760 || ($x1!=$x2 && $y1!=$y2)} {return 0}
        foreach box $obstacles {
            lassign $box left top right bottom
            if {$x1<=$right && $x2>=$left && $y1<=$bottom && $y2>=$top} {return 0}
        }
        set prev $next
    }
    return 1
}

proc ::capture_bridge::route_path {a b obstacles} {
    if {$a eq $b} {return {}}
    lassign $a x y
    lassign $b u v
    set candidates {}
    if {$x==$u || $y==$v} {
        lappend candidates [list $a $b]
    } else {
        lappend candidates [list $a [list $u $y] $b] [list $a [list $x $v] $b]
    }
    set xs [list [expr {10*(($x+$u)/20)}]]
    set ys [list [expr {10*(($y+$v)/20)}]]
    foreach margin {20 60 120 200} {
        lappend xs [expr {min($x,$u)-$margin}] [expr {max($x,$u)+$margin}]
        lappend ys [expr {min($y,$v)-$margin}] [expr {max($y,$v)+$margin}]
    }
    if {$x!=$u} {
        foreach mid $ys {lappend candidates [list $a [list $x $mid] [list $u $mid] $b]}
    }
    if {$y!=$v} {
        foreach mid $xs {lappend candidates [list $a [list $mid $y] [list $mid $v] $b]}
    }
    foreach path $candidates {
        if {[route_clear $path $obstacles]} {return $path}
    }
    return {}
}

proc ::capture_bridge::route_pairs {name spec pageMap tips obstacles st} {
    variable routes
    set pairs {}
    set counts {}
    set reports {}
    foreach c [dict get $spec components] {
        dict for {pin net} [dict get $c connections] {dict incr counts $net}
    }
    if {[dict exists $spec bus_trunks]} {
        foreach trunk [dict get $spec bus_trunks] {
            set x [dict get $trunk x]
            set y [dict get $trunk y]
            set h [expr {30*(1+abs([dict get $trunk start]-[dict get $trunk end]))+40}]
            dict lappend obstacles [dict get $trunk page] [list [expr {$x-20}] [expr {$y-20}] [expr {$x+170}] [expr {$y+$h}]]
        }
    }
    dict for {ref pins} $tips {
        dict for {pin tip} $pins {
            lassign $tip page x y net px py
            dict lappend pairs $net [list $page $x $y $px $py]
        }
    }
    dict for {net ends} $pairs {
        if {[llength $ends]!=2 || [dict get $counts $net]!=2} {continue}
        lassign [lindex $ends 0] page x y
        lassign [lindex $ends 1] page2 u v
        if {$page ne $page2} {continue}
        if {[llength $reports]>=256} {error "Too many two-pin nets for route_pairs"}
        set boxes [dict get $obstacles $page]
        dict for {other points} $pairs {
            foreach end $points {
                lassign $end pn ex ey px py
                if {$pn ne $page} {continue}
                if {$net eq $other} {
                    # Leave the endpoint open but block a turn back into its own stub.
                    set ex [expr {$ex+(($px>$ex)-($px<$ex))}]
                    set ey [expr {$ey+(($py>$ey)-($py<$ey))}]
                }
                lappend boxes [rectangle [list $px $py] [list $ex $ey]]
            }
        }
        set path [route_path [list $x $y] [list $u $v] $boxes]
        set coords {}
        set pg [dict get $pageMap $page]
        set prev {}
        foreach next $path {
            if {[llength $prev]} {
                nonnull [$pg NewWireScalar $st [point {*}$prev] [point {*}$next]]
                check $st
                dict lappend obstacles $page [rectangle $prev $next 5]
            }
            lappend coords [json::write array {*}$next]
            set prev $next
        }
        lappend reports [json::write object net [json::write string $net] page [json::write string $page] points [json::write array {*}$coords]]
    }
    set routes($name) [json::write array {*}$reports]
}
