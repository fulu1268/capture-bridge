import tempfile
import unittest
from pathlib import Path

from knowledge import KnowledgeStore


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = KnowledgeStore(Path(self.temp.name) / 'knowledge.sqlite3')

    def test_duplicate_document_preserves_page_source(self):
        args = ('a' * 64, 'ADC datasheet', 'G', ['VA supply 2.7 to 5.25 V', 'pin 15 DOUT'])
        first = self.store.put_document(*args)
        self.assertEqual(self.store.put_document(*args), first)
        self.assertEqual(self.store.get_page(first, 2)['text'], 'pin 15 DOUT')
        self.assertEqual(len(self.store.search('DOUT')), 1)

    def test_rejects_missing_source_page_without_replacing_part(self):
        doc = self.store.put_document('b' * 64, 'ADC', 'G', ['pin table'])
        part = {'mpn':'ADC', 'package':'PW', 'reviewed':True,
                'pins':{'1':{'name':'CS', 'source':{'document_id':doc,'page':1}}}}
        self.store.put_part(part)
        part['pins']['1']['source']['page'] = 9
        with self.assertRaises(ValueError):
            self.store.put_part(part)
        self.assertEqual(self.store.get_part('ADC', 'PW')['pins']['1']['source']['page'], 1)

    def test_unreviewed_part_is_stored_but_not_usable_for_generation(self):
        doc = self.store.put_document('c' * 64, 'ADC', 'G', ['pins'])
        self.store.put_part({'mpn':'ADC','package':'PW','reviewed':False,
                             'pins':{'1':{'name':'CS','source':{'document_id':doc,'page':1}}}})
        with self.assertRaises(ValueError):
            self.store.get_part('ADC','PW', require_reviewed=True)

    def test_literal_search_and_empty_query(self):
        self.store.put_document('d' * 64, 'ADC', 'G', ['100% tested', 'other'])
        self.assertEqual(len(self.store.search('%')), 1)
        with self.assertRaises(ValueError):
            self.store.search('')

    def test_evidence_only_record_cannot_be_reviewed(self):
        doc = self.store.put_document('e'*64, 'FPGA packaging', 'H', ['package'])
        p = {'mpn':'FPGA','package':'FC484M','reviewed':False,'pins':{},
             'facts':[{'name':'package','value':'FC484M','source':{'document_id':doc,'page':1}}]}
        self.store.put_part(p)
        self.assertFalse(self.store.get_part('FPGA','FC484M')['reviewed'])
        p['reviewed'] = True
        with self.assertRaises(ValueError): self.store.put_part(p)

    def test_malformed_fact_and_boolean_page_rejected(self):
        doc = self.store.put_document('f'*64, 'ADC', 'A', ['pins'])
        for fact in (None, {'source':{'document_id':doc,'page':True}}):
            with self.subTest(fact=fact), self.assertRaises(ValueError):
                self.store.put_part({'mpn':'X','package':'Y','reviewed':False,'pins':{},'facts':[fact]})
