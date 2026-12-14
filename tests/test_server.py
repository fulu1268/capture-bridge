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
