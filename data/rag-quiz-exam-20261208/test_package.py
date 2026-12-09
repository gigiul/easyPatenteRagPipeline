"""Meaningful preflight checks: stale inputs and unusable embeddings must never render SQL."""
import copy
import json
from pathlib import Path
import unittest
import prepare


class CorpusPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle=json.loads((prepare.PACKAGE/'patch.json').read_text())

    def test_scoped_addition(self):
        prepare.validate(self.bundle)
        rows=self.bundle['rows']
        self.assertEqual(len({r['id'] for r in rows}),22)
        self.assertTrue(all(r['category_id'] is None for r in rows))
        self.assertEqual(sum(r['chunk_type']=='study_tip' for r in rows),10)
        self.assertEqual(sum(r['chunk_type']=='exam_procedure' for r in rows),12)
        self.assertTrue(all(r['page_start'] is None and r['page_end'] is None for r in rows))
        sql=prepare.render(self.bundle)
        self.assertNotIn('UPDATE public.manual_chunks',sql)
        self.assertNotIn('DELETE FROM',sql)
        self.assertNotIn('CREATE OR REPLACE FUNCTION',sql)
        self.assertIn('Base corpus drift',sql)

    def test_zero_vector_refused(self):
        broken=copy.deepcopy(self.bundle);broken['rows'][0]['embedding']=[0]*768
        with self.assertRaises(AssertionError):prepare.render(broken)

    def test_dimension_refused(self):
        broken=copy.deepcopy(self.bundle);broken['rows'][0]['embedding'].pop()
        with self.assertRaises(AssertionError):prepare.render(broken)

    def test_text_without_reembedding_refused(self):
        broken=copy.deepcopy(self.bundle);broken['rows'][0]['text']+=' Changed rule'
        with self.assertRaises(AssertionError):prepare.render(broken)

    def test_reference_space_refused(self):
        broken=copy.deepcopy(self.bundle);broken['embedding_audit']['reference_cosines'][0]=.5
        with self.assertRaises(AssertionError):prepare.render(broken)

    def test_statistics_not_promoted_to_guarantees(self):
        rows=self.bundle['rows']
        absolute=next(r for r in rows if '/absolute-words/' in r['chunk_id'])
        self.assertIn('Anche una frase assoluta può essere vera',absolute['text'])
        hours=next(r for r in rows if '/mandatory-hours/' in r['chunk_id'])
        self.assertIn('decreto dirigenziale',hours['text'])
        self.assertIn('data di rilascio del foglio rosa',hours['text'])


if __name__=='__main__':unittest.main(verbosity=2)
