import copy
import unittest
from circuit import validate_circuit, compare_connectivity


class CircuitTests(unittest.TestCase):
    def setUp(self):
        self.part = {'mpn': 'ADC', 'package': 'PW', 'reviewed': True,
                     'pins': {'1': {'name': 'IN'}, '2': {'name': 'OUT'}}}
        self.spec = {'name': 'test', 'components': [
            {'ref': 'U1', 'mpn': 'ADC', 'package': 'PW', 'x': 300, 'y': 200,
             'value': 'ADC', 'connections': {'1': 'INPUT', '2': 'OUTPUT'}}]}

    def test_valid_part_expands_reviewed_pins(self):
        out = validate_circuit(self.spec, lambda *_: self.part)
        self.assertEqual(out['components'][0]['pins'], self.part['pins'])
        self.assertNotIn('pins', self.spec['components'][0])

    def test_unknown_or_missing_pin_rejected(self):
        for mapping in ({'1': 'A'}, {'1': 'A', '3': 'B'}):
            with self.subTest(mapping=mapping):
                self.spec['components'][0]['connections'] = mapping
                with self.assertRaises(ValueError):
                    validate_circuit(self.spec, lambda *_: self.part)

    def test_unreviewed_duplicate_and_overlap_rejected(self):
        self.part['reviewed'] = False
        with self.assertRaises(ValueError):
            validate_circuit(self.spec, lambda *_: self.part)
        self.part['reviewed'] = True
        self.spec['components'].append(copy.deepcopy(self.spec['components'][0]))
        with self.assertRaises(ValueError):
            validate_circuit(self.spec, lambda *_: self.part)

    def test_injection_and_invalid_coordinates_rejected(self):
        for field, value in [('ref', 'U1;exec bad'), ('x', float('nan')), ('x', True)]:
            spec = copy.deepcopy(self.spec)
            spec['components'][0][field] = value
            with self.assertRaises(ValueError):
                validate_circuit(spec, lambda *_: self.part)
        self.spec['name'] = '../overwrite'
        with self.assertRaises(ValueError):
            validate_circuit(self.spec, lambda *_: self.part)

    def test_builtin_passive_has_exact_two_pins(self):
        self.spec['components'][0] = {'ref': 'R1', 'kind': 'R', 'value': '100',
            'x': 100, 'y': 100, 'connections': {'1': 'A', '2': 'B'}}
        self.assertEqual(validate_circuit(self.spec, None)['components'][0]['kind'], 'R')

    def test_page_separates_layout_but_not_reference_identity(self):
        other = copy.deepcopy(self.spec['components'][0])
        other.update(ref='U2', page='POWER')
        self.spec['components'].append(other)
        out = validate_circuit(self.spec, lambda *_: self.part)
        self.assertEqual([c['page'] for c in out['components']], ['PAGE1', 'POWER'])
        other['ref'] = 'U1'
        with self.assertRaises(ValueError):
            validate_circuit(self.spec, lambda *_: self.part)

    def test_exposed_pad_and_inductor_are_supported_without_dropping_pins(self):
        self.part['pins']['EP'] = {'name':'DAP'}
        self.spec['components'][0]['connections']['EP'] = 'GND'
        self.spec['components'].append({'ref':'L1','kind':'L','value':'2.2u',
            'page':'POWER','x':300,'y':200,'connections':{'1':'SW','2':'VOUT'}})
        out = validate_circuit(self.spec, lambda *_: self.part)
        self.assertEqual(set(out['components'][0]['pins']), {'1','2','EP'})
        self.assertEqual(out['components'][1]['kind'], 'L')

    def test_invalid_page_and_pin_identifiers_are_rejected(self):
        self.spec['components'][0]['page'] = '../outside'
        with self.assertRaises(ValueError):
            validate_circuit(self.spec, lambda *_: self.part)

    def test_duplicate_observed_pin_is_not_silently_overwritten(self):
        observed={'components':[{'ref':'U1','pins':[{'number':'1','net':'WRONG'},{'number':'1','net':'INPUT'},{'number':'2','net':'OUTPUT'}]}]}
        self.assertFalse(compare_connectivity(self.spec,observed)['passed'])

    def test_cross_page_names_require_same_schematic_net_identity(self):
        self.spec['components'][0]['page']='A'
        other=copy.deepcopy(self.spec['components'][0]); other.update(ref='U2',page='B')
        self.spec['components'].append(other)
        observed={'components':[{'ref':ref,'pins':[{'number':'1','net':'INPUT','schematic_net_id':i},{'number':'2','net':'OUTPUT','schematic_net_id':200}]} for ref,i in [('U1',100),('U2',101)]]}
        self.assertFalse(compare_connectivity(self.spec,observed)['passed'])
        observed['components'][1]['pins'][0]['schematic_net_id']=100
        self.assertTrue(compare_connectivity(self.spec,observed)['passed'])
        del observed['components'][0]['pins'][0]['schematic_net_id']
        self.assertFalse(compare_connectivity(self.spec,observed)['passed'])


if __name__ == '__main__':
    unittest.main()
