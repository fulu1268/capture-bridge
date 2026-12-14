import tkinter
import unittest
from pathlib import Path
from circuit import validate_circuit
from workflow import verify_readback


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.t = tkinter.Tcl()
        file = Path(__file__).resolve().parents[1] / 'routing.tcl'
        self.t.call('source', file.as_posix())

    def route(self, a, b, rects):
        return self.t.call('::capture_bridge::route_path', a, b, rects)

    def test_straight_and_bent_wires(self):
        self.assertEqual(len(self.route((100, 100), (300, 100), ())), 2)
        self.assertEqual(len(self.route((100, 100), (300, 200), ())), 3)

    def test_routes_around_intervening_part(self):
        path = self.route((100, 100), (300, 100), ((160, 60, 230, 140),))
        self.assertEqual(len(path), 4)
        self.assertTrue(int(path[1][1]) < 60 or int(path[1][1]) > 140)

    def test_no_route_keeps_aliases(self):
        self.assertFalse(self.route((100, 100), (300, 100), ((90, 90, 110, 110),)))
        self.assertFalse(self.route((100, 100), (100, 100), ()))

    def test_route_readback_is_required(self):
        spec = validate_circuit(
            dict(
                name='TEST',
                route_pairs=True,
                components=[
                    dict(ref='R1', kind='R', value='1k', x=200, y=200, connections={'1': 'A', '2': 'B'})
                ],
            ),
            None,
        )
        self.assertTrue(spec['route_pairs'])
        self.assertFalse(verify_readback(spec, dict(components=[], segments=[]))['passed'])
        with self.assertRaises(ValueError):
            validate_circuit(dict(spec, join_stubs=True), None)
