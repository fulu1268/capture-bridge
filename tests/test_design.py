import copy
import unittest
from unittest.mock import patch

import server


def part(ref='D1'):
    return dict(
        kind='OLB',
        ref=ref,
        library='pspice/analog.olb',
        symbol='R',
        value='10k',
        connections={'1': 'VIN', '2': 'SENSE'},
    )


class DesignTests(unittest.TestCase):
    def test_layout_is_deterministic_and_keeps_manual_anchors(self):
        anchor = dict(part('R1'), x=200, y=200)
        spec = dict(name='AUTO', components=[part(), anchor, part('R2')])
        orig = copy.deepcopy(spec)
        out = server.circuit_layout(spec)
        self.assertEqual(spec, orig)
        self.assertEqual(out, server.circuit_layout(spec))
        self.assertEqual(anchor, out['components'][1])
        self.assertEqual(len({(c['x'], c['y']) for c in out['components']}), 3)
        self.assertEqual(len(server.circuit_validate(out)['components']), 3)

    def test_invalid_olb_inputs(self):
        for bad in [
            dict(library='../test.olb'),
            dict(symbol='bad;cmd'),
            dict(unit=-1),
            dict(unit=True),
            dict(connections={'1': 'ONE', '2': 'IN'}, library='C:/x.olb'),
        ]:
            comp = dict(part(), x=200, y=200)
            comp.update(bad)
            with self.assertRaises(ValueError):
                server.circuit_validate(dict(name='TEST', components=[comp]))

    def test_invalid_copy_edits_do_not_reach_capture(self):
        with patch.object(server, 'client') as client:
            for name, edits in [
                ('src', [dict(ref='R1', value='2k')]),
                ('NEW', []),
                ('NEW', [dict(ref='R1', x=10)]),
                ('NEW', [dict(ref='R1', footprint='../bad')]),
                ('NEW', [dict(ref='R1', value='a'), dict(ref='R1', value='b')]),
            ]:
                with self.assertRaises(ValueError):
                    server.capture_edit_copy('SRC', name, edits)
            client.request.assert_not_called()

    def test_netlist_separates_pages_and_flags_empty_nets(self):
        with patch.object(server, 'client') as client:
            client.request.return_value = dict(
                pages=['P', 'Q'],
                components=[
                    dict(page=p, ref=ref, pins=[dict(number='1', net='VIN'), dict(number='2', net='')])
                    for p, ref in [('P', 'R1'), ('Q', 'R2')]
                ],
            )
            result = server.capture_netlist()
            self.assertEqual(len(result['nets']), 2)
            self.assertEqual(result['unconnected'], ['R1.2', 'R2.2'])
            self.assertEqual(result['nets'][0]['nodes'], ['R1.1'])

    def test_partial_location_refused(self):
        with self.assertRaises(ValueError):
            server.circuit_layout(dict(name='TEST', components=[dict(part(), x=200)]))

    def test_erc_reports_conflicts_and_unknown_types(self):
        spec = dict(
            name='ERC',
            components=[
                dict(
                    ref='U1',
                    mpn='A',
                    package='B',
                    x=300,
                    y=300,
                    value='X',
                    connections={'1': 'BUS', '2': 'BUS', '3': 'NC', '4': 'SINGLE'},
                )
            ],
        )
        db = dict(
            reviewed=True,
            pins={
                str(i + 1): dict(name='P' + str(i), type=t)
                for i, t in enumerate(['output', 'output', 'nc', 'input'])
            },
        )
        with patch.object(server, 'store') as store:
            store.return_value.get_part.return_value = db
            result = server.circuit_erc(spec)
            self.assertEqual(result['status'], 'FAIL')
            self.assertIn('multiple_outputs', [r['rule'] for r in result['issues']])
            self.assertIn('single_pin', [r['rule'] for r in result['issues']])
        result = server.circuit_erc(dict(name='OLB', components=[dict(part(), x=200, y=200)]))
        self.assertEqual(result['status'], 'REVIEW')
        self.assertEqual(result['unknown_pins'], ['D1.1', 'D1.2'])

    def test_bus_expansion_retains_order_and_blocks_overwrites(self):
        spec = dict(name='A', components=[dict(part(), connections={})])
        bus = dict(name='DATA', start=1, end=0, targets=[dict(ref='D1', pins=['1', '2'])])
        out = server.circuit_expand_buses(spec, [bus])
        self.assertEqual(out['components'][0]['connections'], {'1': 'DATA1', '2': 'DATA0'})
        self.assertFalse(spec['components'][0]['connections'])
        for invalid in [dict(bus, start=3), dict(bus, end=-2), dict(bus, name='a!')]:
            with self.assertRaises(ValueError):
                server.circuit_expand_buses(spec, [invalid])
        with self.assertRaises(ValueError):
            server.circuit_expand_buses(out, [bus])

    def test_erc_does_not_assume_same_net_across_pages(self):
        parts = [dict(part(ref), page=page, x=200, y=200) for ref, page in [('R1', 'P'), ('R2', 'Q')]]
        report = server.circuit_erc(dict(name='TEST', components=parts))
        self.assertEqual(len([r for r in report['issues'] if r['rule'] == 'single_pin']), 4)

    def test_library_inspection_is_bounded(self):
        with patch.object(server, 'client') as client:
            for path, sym in [('../abc.olb', 'C'), ('abc.olb', 'bad;call'), ('abc.olb', '')]:
                with self.assertRaises(ValueError):
                    server.capture_library_part(path, sym)
            client.request.assert_not_called()
            server.capture_library_part('discrete.olb', 'DIODE ZENER31')
            client.request.assert_called_once_with(
                'library_part', library='discrete.olb', symbol='DIODE ZENER31'
            )

    def test_flat_netlist_requires_managed_design_name(self):
        with patch.object(server, 'client') as client:
            with self.assertRaises(ValueError):
                server.capture_flat_nets('../x')
            client.request.assert_not_called()
            client.request.side_effect = [dict(available=False, nets=[]), dict(components=[])]
            server.capture_flat_nets('ABC')
            self.assertEqual(client.request.call_args_list[0].args, ('flat_nets',))

    def test_large_symbol_splits_once_per_physical_pin(self):
        source = dict(
            ref='U7',
            mpn='FPGA',
            package='BGA',
            value='FPGA',
            connections={str(i): 'N' + str(i) for i in range(1, 485)},
        )
        db = dict(reviewed=True, pins={n: dict(name='P' + n) for n in source['connections']})
        with patch.object(server, 'store') as store:
            store.return_value.get_part.return_value = db
            out = server.circuit_partition(dict(name='FPGA', components=[source]), 'U7')
            self.assertEqual(len(out['components']), 8)
            placed = server.circuit_layout(out)
            normalized = server.circuit_validate(placed)
            self.assertEqual(sum(len(c['pins']) for c in normalized['components']), 484)
            self.assertEqual(normalized['components'][7]['ref'], 'U7H')
            self.assertEqual(normalized['components'][0]['physical_ref'], 'U7')
            placed['components'].pop()
            with self.assertRaises(ValueError):
                server.circuit_validate(placed)

    def test_partition_rejects_overlapping_sections(self):
        source = dict(
            ref='U1',
            mpn='X',
            package='A',
            value='X',
            connections={'1': 'A', '2': 'B', '3': 'C', '4': 'D'},
        )
        with self.assertRaises(ValueError):
            server.circuit_partition(
                dict(name='X', components=[source]), 'U1', [['1', '2'], ['2', '3', '4']]
            )

    def test_olb_bad_pin_map_rejected_before_write(self):
        spec = dict(name='ABC', components=[dict(part(), x=200, y=200)])
        with patch.object(server, 'client') as client:
            client.request.return_value = dict(
                units=[dict(unit=0, designator='', pins=[dict(number='3'), dict(number='1')])]
            )
            with self.assertRaisesRegex(ValueError, 'pin'):
                server.circuit_generate(spec)
            client.request.assert_called_once_with(
                'library_part', library='pspice/analog.olb', symbol='R'
            )

    def test_incomplete_flat_export_is_flagged(self):
        with patch.object(server, 'client') as client:
            client.request.side_effect = [
                dict(available=True, nets=[dict(net='A', nodes=['R1.1'])]),
                dict(
                    components=[
                        dict(ref='R1', pins=[dict(number='1', net='A'), dict(number='2', net='B')])
                    ]
                ),
            ]
            report = server.capture_flat_nets('TEST')
            self.assertFalse(report['complete'])
            self.assertEqual(report['missing'], ['R1.2'])

    def test_wrong_flat_label_cannot_pass(self):
        with patch.object(server, 'client') as client:
            client.request.side_effect = [
                dict(available=True, nets=[dict(net='B', nodes=['R1.1'])]),
                dict(components=[dict(ref='R1', pins=[dict(number='1', net='A')])]),
            ]
            self.assertFalse(server.capture_flat_nets('TEST')['complete'])

    def test_generated_ic_stubs_cannot_touch(self):
        db = dict(reviewed=True, pins={'1': {'name': 'P1'}, '2': {'name': 'P2'}})
        parts = [
            dict(ref=r, value='IC', kind='IC', mpn='X', package='P', connections={'1': 'A', '2': 'B'})
            for r in ('U1', 'U2')
        ]
        with patch.object(server, 'store') as store:
            store.return_value.get_part.return_value = db
            out = server.circuit_layout(dict(name='DUAL', components=parts))
            first, second = out['components']
            self.assertGreater(second['x'] - first['x'], 310)
            second['x'] = first['x'] + 320
            server.circuit_validate(out)
            second['x'] = first['x'] + 310
            with self.assertRaises(ValueError):
                server.circuit_validate(out)

    def test_cross_page_requires_independent_flat_verification(self):
        from workflow import verify_readback

        parts = [
            dict(page=p, ref=r, connections={'1': 'SHARED'}) for p, r in [('A', 'R1'), ('B', 'R2')]
        ]
        actual = dict(
            components=[
                dict(
                    page=c['page'],
                    ref=c['ref'],
                    pins=[dict(number='1', net='SHARED', schematic_net_id=19)],
                )
                for c in parts
            ],
            expand_status=1021,
        )
        spec = dict(components=parts)
        self.assertFalse(verify_readback(spec, actual)['passed'])
        actual['flat_nets'] = dict(available=True, nets=[dict(net='SHARED', nodes=['R1.1', 'R2.1'])])
        report = verify_readback(spec, actual)
        self.assertTrue(report['passed'])
        self.assertEqual(report['expand_status'], 1021)
        actual['flat_nets']['nets'][0]['nodes'].pop()
        self.assertFalse(verify_readback(spec, actual)['passed'])

    def test_bus_trunks_must_cover_existing_page_members_and_clear_parts(self):
        spec = dict(
            name='BUS', components=[dict(part(), x=200, y=200, connections={'1': 'D0', '2': 'D1'})]
        )
        trunk = dict(page='PAGE1', name='D', start=1, end=0, x=900, y=200)
        spec['bus_trunks'] = [trunk]
        self.assertEqual(server.circuit_validate(spec)['bus_trunks'], [trunk])
        for change in [dict(start=2), dict(page='OTHER'), dict(x=200), dict(x=201), dict(y=2700)]:
            spec['bus_trunks'] = [dict(trunk, **change)]
            with self.assertRaises(ValueError):
                server.circuit_validate(spec)

    def test_absent_native_bus_is_detected(self):
        from workflow import verify_readback

        spec = dict(components=[], bus_trunks=[dict(page='A', name='D', start=0, end=1, x=100, y=100)])
        self.assertFalse(verify_readback(spec, dict(components=[]))['passed'])

    def test_join_stubs_is_explicit(self):
        spec = dict(name='A', components=[dict(part(), x=200, y=200)], join_stubs='yes')
        with self.assertRaises(ValueError):
            server.circuit_validate(spec)

    def test_split_bus_geometry_checked_for_gaps_and_wrong_labels(self):
        from workflow import verify_readback

        spec = dict(components=[], bus_trunks=[dict(page='P', name='D', start=1, end=0, x=100, y=100)])
        obs = dict(
            components=[],
            bus_entry_count=2,
            buses=[
                dict(page='P', name='D[1..0]', x1=100, x2=100, y1=i, y2=j)
                for i, j in [(100, 120), (120, 150), (150, 180)]
            ],
        )
        self.assertTrue(verify_readback(spec, obs)['passed'])
        obs['buses'][1]['name'] = 'X'
        self.assertFalse(verify_readback(spec, obs)['passed'])
        obs['buses'].pop(1)
        self.assertFalse(verify_readback(spec, obs)['passed'])

    def test_saved_design_inventory_does_not_write(self):
        with patch.object(server, 'client') as client:
            client.request.return_value = {'designs': []}
            self.assertEqual(server.capture_list_designs(), {'designs': []})
            client.request.assert_called_once_with('list_designs')
