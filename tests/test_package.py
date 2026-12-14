import unittest
from workflow import verify_readback, export_rows


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.spec = {
            'components': [
                dict(
                    ref='U1' + tag,
                    kind='IC',
                    unit=i,
                    physical_ref='U1',
                    connections={str(i + 1): 'N' + tag},
                )
                for i, tag in enumerate('AB')
            ]
        }
        self.actual = {
            'components': [
                dict(
                    ref='U1' + tag,
                    unit=i,
                    physical_ref='U1',
                    package_name='MCP_U1',
                    package_size=2,
                    pins=[dict(number=str(i + 1), net='N' + tag)],
                )
                for i, tag in enumerate('AB')
            ]
        }

    def test_two_units_are_one_physical_component(self):
        self.assertTrue(verify_readback(self.spec, self.actual)['passed'])
        rows = export_rows(self.actual)
        self.assertEqual(len(rows['physical_bom']), 1)
        self.assertEqual(rows['physical_bom'][0]['units'], ['U1A', 'U1B'])
        self.assertEqual(rows['physical_bom'][0]['ref'], 'U1')

    def test_mismatched_package_is_never_a_pass(self):
        for k, v in [
            ('package_name', 'OTHER'),
            ('unit', 0),
            ('physical_ref', 'U2'),
            ('package_size', 1),
        ]:
            with self.subTest(field=k):
                self.setUp()
                self.actual['components'][1][k] = v
                self.assertFalse(verify_readback(self.spec, self.actual)['passed'])

    def test_native_flat_nets_use_package_reference(self):
        from workflow import check_flat_nets

        data = dict(
            available=True, nets=[dict(net='NA', nodes=['U1.1']), dict(net='NB', nodes=['U1.2'])]
        )
        self.assertTrue(check_flat_nets(data, self.actual)['complete'])
        data['nets'][0]['nodes'] = ['U1.2']
        self.assertFalse(check_flat_nets(data, self.actual)['complete'])
