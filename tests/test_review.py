import copy
import unittest
from review import review_circuit


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.spec={'name':'NTC_TEST','components':[
            {'ref':'TH1','mpn':'NTC','package':'RADIAL','value':'10k','value_si':10000,'connections':{'1':'SENSE','2':'GND'}},
            {'ref':'R1','kind':'R','value':'22.8k','value_si':22800,'connections':{'1':'VOUT','2':'FB'}},
            {'ref':'R2','kind':'R','value':'10k','value_si':10000,'connections':{'1':'FB','2':'GND'}}]}
        self.part={'reviewed':True,'pins':{'1':{},'2':{}},'facts':[{'name':'operating_temperature_c','value':{'min':-40,'max':125},'source':{'document_id':'a'*64,'page':1}}]}
        self.get=lambda *_: self.part

    def run_check(self, check, observed=None):
        return review_circuit(self.spec,{'checks':[{'id':'check','title':'Test',**check}]},self.get,observed)

    def test_temperature_outside_rating_fails_even_if_accepted(self):
        r=self.run_check({'kind':'temperature','ref':'TH1','min_c':-55,'max_c':125,
                          'accepted_exception':'User accepts measurement outside rating'})
        self.assertEqual(r['checks'][0]['status'],'FAIL')
        self.assertFalse(r['release_ready'])

    def test_no_capture_observation_is_not_run(self):
        r=self.run_check({'kind':'connectivity'})
        self.assertEqual(r['checks'][0]['status'],'NOT_RUN')

    def test_actual_values_require_observation_and_detect_changed_resistor(self):
        self.assertEqual(self.run_check({'kind':'capture_values'})['checks'][0]['status'],'NOT_RUN')
        observed={'components':[{'ref':'TH1','value':'10k'}, {'ref':'R1','value':'10k'}, {'ref':'R2','value':'10k'}]}
        self.assertEqual(self.run_check({'kind':'capture_values'},observed)['checks'][0]['status'],'FAIL')
        observed['components'][1]['value']='22.8k'
        self.assertEqual(self.run_check({'kind':'capture_values'},observed)['checks'][0]['status'],'PASS')

    def test_inconsistent_printed_resistance_cannot_pass_divider(self):
        self.spec['components'][1]['value']='1k'
        check={'kind':'divider','top':'R1','bottom':'R2','output_net':'VOUT','feedback_net':'FB','ground_net':'GND','reference_v':1.006,'target_v':3.3,'relative_tolerance':0.01}
        self.assertEqual(self.run_check(check)['checks'][0]['status'],'FAIL')

    def test_missing_pin_and_null_expected_net_cannot_pass(self):
        self.assertEqual(self.run_check({'kind':'pin_net','ref':'TH1','pin':'BAD','net':None})['checks'][0]['status'],'FAIL')

    def test_empty_circuit_cannot_pass_actual_checks(self):
        with self.assertRaises(ValueError):
            review_circuit({'name':'EMPTY','components':[]},{'checks':[{'id':'x','title':'x','kind':'connectivity'}]},self.get,{'components':[]})

    def test_observed_wrong_connection_fails(self):
        observed={'components':[{'ref':c['ref'],'pins':[{'number':n,'net':v} for n,v in c['connections'].items()]} for c in self.spec['components']]}
        observed['components'][0]['pins'][0]['net']='WRONG'
        self.assertEqual(self.run_check({'kind':'connectivity'},observed)['checks'][0]['status'],'FAIL')

    def test_pin_net_and_value_fail_on_bad_spec(self):
        self.assertEqual(self.run_check({'kind':'pin_net','ref':'TH1','pin':'1','net':'WRONG'})['checks'][0]['status'],'FAIL')
        self.assertEqual(self.run_check({'kind':'value','ref':'R1','expected_si':10000,'relative_tolerance':0.001})['checks'][0]['status'],'FAIL')

    def test_feedback_checks_topology_as_well_as_ratio(self):
        check={'kind':'divider','top':'R1','bottom':'R2','output_net':'VOUT','feedback_net':'FB','ground_net':'GND','reference_v':1.006,'target_v':3.3,'relative_tolerance':0.01}
        self.assertEqual(self.run_check(check)['checks'][0]['status'],'PASS')
        self.spec['components'][1]['connections']['1']='GND'
        self.assertEqual(self.run_check(check)['checks'][0]['status'],'FAIL')

    def test_manual_never_auto_passes(self):
        self.assertEqual(self.run_check({'kind':'manual','evidence':'claimed complete','status':'PASS'})['checks'][0]['status'],'NOT_RUN')

    def test_unreviewed_or_unknown_part_fails(self):
        self.part['reviewed']=False
        self.assertEqual(self.run_check({'kind':'part_reviewed','ref':'TH1'})['checks'][0]['status'],'FAIL')

    def test_duplicate_unknown_kind_and_nonfinite_rejected(self):
        for checklist in ({'checks':[{'id':'x','title':'x','kind':'manual'}]*2},
                          {'checks':[{'id':'x','title':'x','kind':'eval'}]},
                          {'checks':[{'id':'x','title':'x','kind':'value','ref':'R1','expected_si':float('nan')}]}):
            with self.subTest(checklist=checklist), self.assertRaises(ValueError):
                review_circuit(self.spec,checklist,self.get)

    def test_report_hash_changes_with_circuit_and_cannot_be_empty_pass(self):
        a=self.run_check({'kind':'manual'})['spec_sha256']
        self.spec['components'][0]['value']='11k'
        self.assertNotEqual(a,self.run_check({'kind':'manual'})['spec_sha256'])
        with self.assertRaises(ValueError): review_circuit(self.spec,{'checks':[]},self.get)

    def test_missing_source_is_not_run(self):
        del self.part['facts'][0]['source']
        self.assertEqual(self.run_check({'kind':'temperature','ref':'TH1','min_c':0,'max_c':100})['checks'][0]['status'],'NOT_RUN')

    def test_capture_footprints_reports_missing_and_mismatched_references(self):
        self.spec['components'][0]['footprint']='NTC_TH'
        self.assertEqual(self.run_check({'kind':'footprints'})['checks'][0]['status'],'NOT_RUN')
        obs=dict(components=[dict(ref=c['ref'],footprint='WRONG') for c in self.spec['components']])
        obs['components'][1]['footprint']=''
        result=self.run_check({'kind':'footprints'},obs)['checks'][0]
        self.assertEqual(result['status'],'FAIL')
        self.assertEqual(result['evidence']['missing'],['R1'])
        self.assertEqual(result['evidence']['mismatched'],['TH1'])

    def test_erc_in_checklist_records_unresolved_pins(self):
        self.spec['components']=[dict(ref='R1',kind='R',value='1k',x=200,y=200,
                                      connections={'1':'INPUT','2':'OUTPUT'})]
        row=self.run_check({'kind':'erc'})['checks'][0]
        self.assertEqual(row['status'],'NOT_RUN')
        self.assertEqual(row['evidence']['status'],'REVIEW')
