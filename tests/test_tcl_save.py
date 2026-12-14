import unittest
import tkinter
from pathlib import Path


class SaveTests(unittest.TestCase):
    def test_dirty_flag_cleared_only_after_all_saves_succeed(self):
        source=(Path(__file__).resolve().parents[1]/'bridge.tcl').read_text(encoding='utf8')
        t=tkinter.Tcl()
        t.eval('''namespace eval ::capture_bridge {}
proc ::capture_bridge::pages {args} {return {page}}
proc ::capture_bridge::cs {x} {return $x}
proc ::capture_bridge::nonnull {x} {return $x}
proc ::capture_bridge::check {x} {if {$x eq "fail"} {error SAVE_FAILED}}
proc ::capture_bridge::session {} {return sess}
proc sch {args} {return ok}
proc design {method args} {if {$method eq "GetSchematic"} {return sch}; if {$method eq "ClearModified"} {set ::cleared 1}; return ok}
proc sess {args} {return $::saveResult}
set cleared 0
set saveResult fail
''')
        start=source.find('proc ::capture_bridge::persist ')
        self.assertNotEqual(start,-1,'A shared save operation must establish the clean state only after success')
        end=source.index('\nproc ',start+1)
        t.eval(source[start:end])
        with self.assertRaisesRegex(tkinter.TclError,'SAVE_FAILED'):
            t.eval('::capture_bridge::persist design status')
        self.assertEqual(t.eval('set cleared'),'0')
        t.eval('set saveResult ok; ::capture_bridge::persist design status')
        self.assertEqual(t.eval('set cleared'),'1')
