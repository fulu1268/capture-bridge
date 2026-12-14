import unittest
from pathlib import Path
import tkinter


class ReloadGuardTests(unittest.TestCase):
    def test_failed_read_can_retry_without_using_unloaded_pointer(self):
        t=tkinter.Tcl()
        t.eval('''namespace eval ::capture_bridge {variable designs [dict create TEST fakeDesign]}
proc GetActivePage {} {error "Command Requires SchematicView"}
proc DboState {} {return status}
proc ::capture_bridge::design {n} {variable designs; return [dict get $designs $n]}
proc fakeDesign {method args} {if {$method eq "GetSchematic"} {return fakeDesign}; return 0}
proc ::capture_bridge::path {n} {return [info nameofexecutable]}
proc ::capture_bridge::session {} {return fakeSession}
proc ::capture_bridge::check {args} {}
proc ::capture_bridge::cs {x} {return $x}
proc ::capture_bridge::nonnull {x} {return $x}
proc ::capture_bridge::inspect {n} {return OK}
set removes 0
set loads 0
proc fakeSession {method args} {
 global removes loads
 if {$method eq "RemoveDesign"} {incr removes; return status}
 incr loads
 if {$loads==1} {error READ_FAILED}
 return fakeDesign
}
''')
        source=(Path(__file__).resolve().parents[1]/'bridge.tcl').read_text(encoding='utf8')
        t.eval(source[source.index('proc ::capture_bridge::load_saved '):source.index('proc ::capture_bridge::inspect ')])
        with self.assertRaisesRegex(tkinter.TclError,'READ_FAILED'):
            t.eval('::capture_bridge::reload TEST')
        self.assertEqual(t.eval('::capture_bridge::reload TEST'),'OK')
        self.assertEqual(t.eval('set removes'),'1')

    def test_dirty_design_is_rejected_before_database_unload(self):
        t=tkinter.Tcl()
        t.eval('''namespace eval ::capture_bridge {}
proc GetActivePage {} {error "Command Requires SchematicView"}
proc DboState {} {return status}
proc ::capture_bridge::design {n} {return fakeDesign}
proc fakeDesign {method args} {if {$method eq "IsModified"} {return 1}; error "unexpected design method"}
proc ::capture_bridge::path {n} {return [info nameofexecutable]}
proc ::capture_bridge::session {} {return fakeSession}
proc fakeSession {args} {error REMOVE_WAS_CALLED}
''')
        source=(Path(__file__).resolve().parents[1]/'bridge.tcl').read_text(encoding='utf8')
        t.eval(source[source.index('proc ::capture_bridge::load_saved '):source.index('proc ::capture_bridge::inspect ')])
        with self.assertRaisesRegex(tkinter.TclError,'Unsaved'):
            t.eval('::capture_bridge::reload TEST')
