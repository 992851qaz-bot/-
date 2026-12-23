# 模擬 Laker 指令（依 Tcl Reference Manual 的語法檢查參數），把動作逐行寫到 stdout
proc opts {argv allowed} {
    set r {}; set k ""
    foreach a $argv {
        if {[string match {-[a-zA-Z]*} $a]} {
            if {[lsearch -exact $allowed $a] < 0} { error "unknown option $a" }
            set k $a; dict set r $k {}
        } elseif {$k eq ""} { error "unexpected $a" } else { dict lappend r $k $a }
    }
    return $r
}
proc lakerNewLib {args} { puts "NEWLIB [opts $args {-lib -path -tech -attachToLib -refTechLib}]" }
proc lakerNewCell {args} {
    set o [opts $args {-lib -cell -withCategory -view -viewType}]
    if {[info exists ::env(CELL_EXISTS)]} { error "cell exists" }
    puts "NEWCELL [lindex [dict get $o -cell] 0]"
}
proc lakerOpenDesign {args} { opts $args {-lib -cell -mode -view -viewType}; return 1 }
proc lakerCreateRect {args} {
    set o [opts $args {-point -layerName -purpose -color -lock}]
    if {[info exists ::env(BAD_LAYER)] && [dict get $o -layerName] eq $::env(BAD_LAYER)} { return "" }
    foreach p [dict get $o -point] { if {![regexp {^\((-?[\d.]+),(-?[\d.]+)\)$} $p]} { error "bad point $p" } }
    puts "RECT [dict get $o -layerName] [dict get $o -purpose] [dict get $o -point]"
    return dbFig1
}
proc lakerCreateText {args} {
    set o [opts $args {-layerName -purpose -point -orient -justify -font -height -text}]
    puts "TEXT [dict get $o -layerName] [dict get $o -point] [dict get $o -text]"
    return dbFig2
}
proc lakerSaveDesign {args} { puts SAVED }
source [lindex $argv 0]
