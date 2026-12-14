import unittest
from unittest.mock import patch
import server


class ServerTests(unittest.TestCase):
    def test_review_gets_observation_from_capture_not_caller(self):
        spec={'name':'TEST','components':[{'ref':'R1','value':'100','connections':{'1':'A','2':'B'}}]}
        checklist={'checks':[{'id':'nets','title':'Capture nets','kind':'connectivity'}]}
        with patch.object(server,'client') as client:
            client.request.return_value={'components':[]}
            result=server.circuit_review(spec,checklist,inspect_capture=True)
            client.request.assert_called_once_with('inspect',name='TEST')
            self.assertTrue(result['capture_observed'])

    def test_validation_failure_never_calls_capture(self):
        with patch.object(server, 'client') as client:
            with self.assertRaises(ValueError):
                server.circuit_generate({'name': '../bad', 'components': []})
            client.request.assert_not_called()

    def test_generation_checks_observed_connectivity(self):
        spec={'name':'TEST', 'components':[{'ref':'R1','kind':'R','value':'100','x':100,'y':100,
                                         'connections':{'1':'A','2':'B'}}]}
        observed={'components':[{'ref':'R1','pins':[{'number':'1','net':'A'},{'number':'2','net':'WRONG'}]}]}
        with patch.object(server, 'client') as client:
            client.request.return_value=observed
            result=server.circuit_generate(spec)
            self.assertFalse(result['verification']['passed'])
            self.assertEqual(client.request.call_count,1)

    def test_mcp_tool_surface(self):
        import asyncio
        names={tool.name for tool in asyncio.run(server.server.list_tools())}
        self.assertTrue({'capture_status','datasheet_import','knowledge_search','knowledge_page',
                         'part_register','part_get','circuit_validate','circuit_generate',
                         'capture_inspect','capture_save','capture_reopen'} <= names)

    def test_verify_detects_property_drift_even_with_correct_nets(self):
        part = dict(ref='R1', kind='R', value='10k', x=200, y=200,
                    footprint='RES_0603', connections={'1':'IN', '2':'OUT'})
        spec = dict(name='SRC', components=[part])
        actual = dict(part, page='PAGE1', pins=[dict(number=k, net=v)
                      for k,v in part['connections'].items()])
        with patch.object(server, 'client') as client:
            client.request.return_value = {'components':[actual]}
            self.assertTrue(server.capture_verify(spec)['passed'])
            client.request.assert_called_once_with('inspect', name='SRC')
            for key in ('footprint','value','x','y','page'):
                client.request.return_value = {'components':[{**actual,key:'changed'}]}
                report = server.capture_verify(spec)
                self.assertFalse(report['passed'])
                self.assertEqual(report['errors'][0]['field'],key)
                self.assertFalse(server.circuit_generate(spec)['verification']['passed'])

    def test_active_page_audit_reports_exact_locations(self):
        with patch.object(server, 'client') as client:
            client.request.return_value = dict(pages=['P'], components=[
                dict(page='P',ref='R1',value='10k',footprint=' ',pins=[dict(number='2',net='')]),
                dict(page='P',ref='C1',value='1u',footprint='CAP',pins=[dict(number='1',net='VDD')])])
            report = server.capture_audit()
            client.request.assert_called_once_with('active_page')
            self.assertEqual(report['missing_footprints'],[dict(page='P',ref='R1')])
            self.assertEqual(report['unnamed_or_unconnected'],[dict(page='P',ref='R1',pin='2')])
            self.assertEqual(report['pin_count'],2)
            self.assertFalse(report['passed'])
