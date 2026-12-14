import copy
import unittest
from workflow import revise, export_rows
from circuit import compare_connectivity


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.spec = {'name':'SRC', 'components':[
            {'ref':'R1','kind':'R','x':200,'y':200,'value':'10k','value_si':10000,
             'connections':{'1':'A','2':'GND'}},
            {'ref':'C1','kind':'C','x':500,'y':200,'value':'1u',
             'connections':{'1':'A','2':'GND'}}]}

    def test_patch_preserves_source_and_drops_stale_si(self):
        original = copy.deepcopy(self.spec)
        result = revise(self.spec, 'REV_B', [
            {'op':'set_value','ref':'R1','value':'2k'},
            {'op':'move','ref':'R1','x':300,'y':400},
            {'op':'connect','ref':'R1','pin':'1','net':'B'},
            {'op':'rename_net','old':'GND','new':'VSS'}], None)
        self.assertEqual(self.spec, original)
        r,c = result['components']
        self.assertNotIn('value_si', r)
        self.assertEqual((r['x'],r['y'],r['value']), (300,400,'2k'))
        self.assertEqual(r['connections'],{'1':'B','2':'VSS'})
        self.assertEqual(c['connections']['2'],'VSS')

    def test_bad_edit_never_modifies_source(self):
        original = copy.deepcopy(self.spec)
        for edit in [{'op':'delete','ref':'U2'}, {'op':'connect','ref':'R1','pin':'3','net':'B'},
                     {'op':'move','ref':'R1','x':500,'y':200},
                     {'op':'rename_net','old':'A','new':'GND'},
                     {'op':'delete','ref':'R1','typo':True}]:
            with self.assertRaises(ValueError):
                revise(self.spec,'REV',[edit],None)
        self.assertEqual(self.spec,original)

    def test_replacement_and_same_name_guard(self):
        c = dict(self.spec['components'][1],ref='C2')
        edits = [{'op':'delete','ref':'C1'},{'op':'add','component':c}]
        with self.assertRaises(ValueError):
            revise(self.spec,'src',edits,None)
        self.assertEqual(revise(self.spec,'REV',edits,None)['components'][1]['ref'],'C2')

    def test_net_id_short_fails(self):
        observed={'components':[{'ref':c['ref'],'pins':[{'number':n,'net':v,'schematic_net_id':1}
            for n,v in c['connections'].items()]} for c in self.spec['components']]}
        self.assertFalse(compare_connectivity(self.spec,observed)['passed'])

    def test_export_keeps_unwired_pins_and_separate_nets(self):
        data={'components':[{'ref':'R1','value':'10k','page':'P','pins':[
            {'number':'1','net':'A','schematic_net_id':5},
            {'number':'2','net':'','schematic_net_id':0}]}]}
        rows=export_rows(data)
        self.assertEqual(rows['bom'][0]['ref'],'R1')
        self.assertEqual(len(rows['pins']),2)
        self.assertEqual(rows['pins'][0]['schematic_net_id'],5)
        self.assertEqual(rows['unconnected'],['R1.2'])

    def test_invalid_changes_fail_before_generation(self):
        for change in [dict(op='add', component=dict(self.spec['components'][0],ref='r1',x=900)),
                       dict(op='set_footprint',ref='R1',footprint='../bad'),
                       dict(op='add',component={})]:
            with self.assertRaises(ValueError):
                revise(self.spec,'REV',[change],None)

    def test_replace_retains_reference(self):
        replacement = dict(self.spec['components'][0],kind='L',value='2u')
        replacement.pop('value_si')
        data = revise(self.spec,'REV',[dict(op='replace',ref='R1',component=replacement)],None)
        self.assertEqual(data['components'][0],replacement)
