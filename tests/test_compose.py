import unittest
import server


class ComposeTests(unittest.TestCase):
    def setUp(self):
        self.blocks = {
            'RC': dict(
                ports=['IN', 'OUT'],
                components=[
                    dict(ref='R1', kind='R', value='10k', connections={'1': 'IN', '2': 'MID'}),
                    dict(ref='C1', kind='C', value='1u', connections={'1': 'MID', '2': 'OUT'}),
                ],
            ),
            'CHANNEL': dict(
                ports=['SIG', 'RETURN'],
                instances=[dict(name='F', block='RC', ports={'IN': 'SIG', 'OUT': 'RETURN'})],
            ),
        }
        self.instances = [
            dict(name=name, block='CHANNEL', ports={'SIG': name + 'IN', 'RETURN': 'GND'})
            for name in ['A', 'B']
        ]

    def test_nested_ports_and_private_nets(self):
        out = server.circuit_compose('TOP', self.blocks, self.instances)
        self.assertEqual(len(out['components']), 4)
        a, _, b, last = out['components']
        self.assertEqual(a['connections'], {'1': 'AIN', '2': 'A_F_MID'})
        self.assertEqual(last['connections'], {'1': 'B_F_MID', '2': 'GND'})
        self.assertNotEqual(a['ref'], b['ref'])
        self.assertEqual([a['page'], b['page']], ['A', 'B'])
        self.assertNotIn('x', self.blocks['RC']['components'][0])
        server.circuit_validate(out)

    def test_reject_cycles_and_missing_ports(self):
        del self.instances[0]['ports']['SIG']
        with self.assertRaises(ValueError):
            server.circuit_compose('TOP', self.blocks, self.instances)
        self.instances[0]['ports']['SIG'] = 'AIN'
        self.blocks['CHANNEL']['instances'] = self.instances
        with self.assertRaises(ValueError):
            server.circuit_compose('TOP', self.blocks, self.instances)

    def test_private_global_collision(self):
        self.instances[1]['ports']['SIG'] = 'A_F_MID'
        with self.assertRaises(ValueError):
            server.circuit_compose('TOP', self.blocks, self.instances)

    def test_duplicate_instance_names_rejected(self):
        self.instances[1]['name'] = 'a'
        with self.assertRaises(ValueError):
            server.circuit_compose('TOP', self.blocks, self.instances)

    def test_native_hierarchy_requires_linked_blocks(self):
        out = server.circuit_compose('TOP', self.blocks, self.instances)
        out['hierarchical'] = True
        data = server.circuit_validate(out)
        self.assertEqual(data['hierarchical'], True)
        for c in out['components']:
            if c['page'] == 'B':
                c['connections'] = {
                    k: 'OTHER' if v == 'GND' else v for k, v in c['connections'].items()
                }
        with self.assertRaises(ValueError):
            server.circuit_validate(out)

    def test_native_block_must_be_present_in_readback(self):
        from workflow import verify_readback

        spec = dict(
            hierarchical=True,
            components=[dict(page=p, ref=p, connections={'1': 'LINK'}) for p in ('A', 'B')],
        )
        observed = dict(
            components=[
                dict(page=p, ref=p, pins=[dict(number='1', net='LINK', schematic_net_id=i)])
                for i, p in enumerate(('A', 'B'), 1)
            ],
            flat_nets=dict(available=True, nets=[dict(net='LINK', nodes=['A.1', 'B.1'])]),
        )
        self.assertFalse(verify_readback(spec, observed)['passed'])
        observed['blocks'] = [
            dict(page=p, view='SUB_' + p, ports=['LINK'], child_ports=['LINK']) for p in ('A', 'B')
        ]
        self.assertTrue(verify_readback(spec, observed)['passed'])
        observed['blocks'][1]['child_ports'] = []
        self.assertFalse(verify_readback(spec, observed)['passed'])
