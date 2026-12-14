import unittest
from unittest.mock import patch
import server


class DrcTests(unittest.TestCase):
    @patch.object(server, 'client')
    def test_disabled_drc_is_not_a_pass(self, client):
        client.request.return_value = {'enabled': False, 'design': 'EXAMPLE', 'rerun': False}
        report = server.capture_drc('EXAMPLE')
        self.assertEqual(report['status'], 'NOT_RUN')
        client.request.assert_called_once_with('drc', expected_design='EXAMPLE', rerun=False)

    @patch.object(server, 'client')
    def test_drc_counts_are_not_fabrication_approval(self, client):
        for count, warning, expected in [
            (0, 0, 'NO_REPORTED_ISSUES'),
            (1, 0, 'ERRORS'),
            (0, 2, 'WARNINGS'),
        ]:
            client.request.return_value = dict(
                enabled=True,
                design='EXAMPLE',
                rerun=False,
                electrical_errors=0,
                physical_errors=count,
                electrical_warnings=warning,
                physical_warnings=0,
            )
            self.assertEqual(server.capture_drc('EXAMPLE')['status'], expected)

    @patch.object(server, 'client')
    def test_rerun_requires_explicit_project_name(self, client):
        with self.assertRaises(ValueError):
            server.capture_drc('', True)
        with self.assertRaises(ValueError):
            server.capture_drc('../design', True)
        client.request.assert_not_called()

    @patch('time.sleep')
    @patch.object(server, 'client')
    def test_rerun_waits_for_online_drc_to_repopulate(self, client, sleep):
        initial = dict(
            enabled=True,
            design='EXAMPLE',
            rerun=True,
            run_result='1',
            electrical_errors=0,
            physical_errors=0,
            electrical_warnings=0,
            physical_warnings=0,
        )
        later = dict(initial, physical_errors=10, electrical_warnings=2, rerun=False)
        client.request.side_effect = [initial, later, later]
        result = server.capture_drc('EXAMPLE', True)
        self.assertEqual(result['status'], 'ERRORS')
        self.assertTrue(result['rerun'])
        self.assertEqual(client.request.call_count, 3)
        self.assertEqual(sum(call.kwargs['rerun'] for call in client.request.call_args_list), 1)
