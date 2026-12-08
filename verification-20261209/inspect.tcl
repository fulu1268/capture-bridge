proc inspect_page {page} {
    set status [DboState]
    set output {}
    set iter [$page NewPartInstsIter $status]
    set part [$iter NextPartInst $status]
    while {$part ne "NULL"} {
        set ref [DboTclHelper_sMakeCString]
        $part GetReference $ref
        set reference [DboTclHelper_sGetConstCharPtr $ref]
        set pins [$part NewPinsIter $status]
        set pin [$pins NextPin $status]
        while {$pin ne "NULL"} {
            set number [DboTclHelper_sMakeCString]
            $pin GetPinNumber $number
            set point [$pin GetOffsetHotSpot $status]
            set net [$pin GetNet $status]
            set netname "UNCONNECTED"
            if {$net ne "NULL"} {
                set name [DboTclHelper_sMakeCString]
                $net GetNetName $name
                set netname [DboTclHelper_sGetConstCharPtr $name]
            }
            lappend output [list $reference [DboTclHelper_sGetConstCharPtr $number] [DboTclHelper_sGetCPointX $point] [DboTclHelper_sGetCPointY $point] $netname]
            set pin [$pins NextPin $status]
        }
        delete_DboPartInstPinsIter $pins
        set part [$iter NextPartInst $status]
    }
    delete_DboPagePartInstsIter $iter
    return [join [lsort $output] "\n"]
}
